"""Phase 5 architecture benchmark runner (ResNet50 vs EfficientNet-B0 on 10% subset)."""

from __future__ import annotations

import argparse
import json
import random
import subprocess
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from ml.training.dataset import DatasetSample, SplitResult, load_group_split_manifest
from ml.training.model import require_torch, resolve_device
from ml.training.train import TrainingConfig, train_model


@dataclass(frozen=True)
class ArchitectureBenchmarkResult:
    """Measured 1-epoch 10% benchmark metrics and full-training estimate."""

    architecture: str
    device: str
    amp_enabled: bool
    initial_batch_size: int
    effective_batch_size: int
    train_samples: int
    val_samples: int
    epoch_time_seconds: float
    throughput_imgs_per_sec: float
    train_loss: float
    val_loss: float
    val_accuracy: float
    peak_gpu_memory_mb: float
    avg_gpu_utilization_pct: float | None
    max_gpu_utilization_pct: float | None
    estimated_full_epoch_minutes: float
    estimated_10_epoch_hours: float
    artifact_dir: str


def build_benchmark_subset(
    split: SplitResult,
    *,
    fraction: float = 0.10,
    seed: int = 42,
) -> SplitResult:
    """Select a deterministic stratified subset of train and val splits."""
    if not (0.0 < fraction <= 1.0):
        raise ValueError("fraction must be in (0, 1].")
    rng = random.Random(seed)

    def _sample_stratified(samples: list[DatasetSample]) -> list[DatasetSample]:
        by_class: dict[str, list[DatasetSample]] = {}
        for sample in samples:
            by_class.setdefault(sample.class_label, []).append(sample)
        selected: list[DatasetSample] = []
        for label in sorted(by_class):
            items = list(by_class[label])
            rng.shuffle(items)
            count = max(1, int(round(len(items) * fraction)))
            selected.extend(items[:count])
        rng.shuffle(selected)
        return selected

    return SplitResult(
        seed=seed,
        train=_sample_stratified(split.train),
        val=_sample_stratified(split.val),
        test=[],
        class_labels=list(split.class_labels),
    )


class _GpuUtilizationSampler:
    """Background nvidia-smi poller for GPU utilization % during benchmark runs."""

    def __init__(self, interval_seconds: float = 1.0) -> None:
        self.interval_seconds = interval_seconds
        self.samples: list[float] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._poll, daemon=True)
        self._thread.start()

    def stop(self) -> tuple[float | None, float | None]:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3.0)
        if not self.samples:
            return None, None
        avg = round(sum(self.samples) / len(self.samples), 1)
        peak = round(max(self.samples), 1)
        return avg, peak

    def _poll(self) -> None:
        while not self._stop.is_set():
            try:
                proc = subprocess.run(
                    [
                        "nvidia-smi",
                        "--query-gpu=utilization.gpu",
                        "--format=csv,noheader,nounits",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=2.0,
                    check=False,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    val = float(proc.stdout.strip().splitlines()[0].strip())
                    self.samples.append(val)
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
            self._stop.wait(self.interval_seconds)


def run_architecture_benchmark(
    *,
    manifest_path: Path,
    dataset_root: Path,
    output_dir: Path,
    architectures: tuple[Literal["resnet50", "efficientnet_b0"], ...] = (
        "resnet50",
        "efficientnet_b0",
    ),
    fraction: float = 0.10,
    batch_size: int = 16,
    seed: int = 42,
    num_workers: int = 0,
    use_pretrained_backbone: bool = True,
) -> list[ArchitectureBenchmarkResult]:
    """Run a 1-epoch 10% benchmark for each architecture under identical conditions."""
    torch, _ = require_torch()
    full_split = load_group_split_manifest(manifest_path)
    sub_split = build_benchmark_subset(full_split, fraction=fraction, seed=seed)
    device = resolve_device("auto")
    full_total_images = len(full_split.train) + len(full_split.val)
    sub_total_images = len(sub_split.train) + len(sub_split.val)
    scale_factor = full_total_images / max(1, sub_total_images)

    results: list[ArchitectureBenchmarkResult] = []
    for arch in architectures:
        if device.startswith("cuda"):
            torch.cuda.empty_cache()
        arch_dir = output_dir / arch
        sampler = _GpuUtilizationSampler() if device.startswith("cuda") else None
        if sampler is not None:
            sampler.start()
        summary = train_model(
            TrainingConfig(
                dataset_root=dataset_root,
                artifact_dir=arch_dir,
                model_name=f"krishinetra-benchmark-{arch}",
                model_version="0.1.0-benchmark",
                architecture=arch,
                task="disease",
                image_size=224,
                batch_size=batch_size,
                learning_rate=1e-4,
                epochs=1,
                seed=seed,
                device=device,
                use_pretrained_backbone=use_pretrained_backbone,
                use_amp=True,
                num_workers=num_workers,
            ),
            sub_split,
        )
        avg_util, max_util = sampler.stop() if sampler is not None else (None, None)
        ep = summary.history[0]
        est_epoch_sec = (ep.duration_seconds or 0.0) * scale_factor
        results.append(
            ArchitectureBenchmarkResult(
                architecture=arch,
                device=device,
                amp_enabled=device.startswith("cuda"),
                initial_batch_size=batch_size,
                effective_batch_size=ep.effective_batch_size or batch_size,
                train_samples=len(sub_split.train),
                val_samples=len(sub_split.val),
                epoch_time_seconds=ep.duration_seconds or 0.0,
                throughput_imgs_per_sec=ep.throughput_imgs_per_sec or 0.0,
                train_loss=ep.train_loss,
                val_loss=ep.val_loss,
                val_accuracy=ep.val_accuracy,
                peak_gpu_memory_mb=ep.peak_gpu_memory_mb or 0.0,
                avg_gpu_utilization_pct=avg_util,
                max_gpu_utilization_pct=max_util,
                estimated_full_epoch_minutes=round(est_epoch_sec / 60.0, 2),
                estimated_10_epoch_hours=round((est_epoch_sec * 10.0) / 3600.0, 2),
                artifact_dir=str(arch_dir),
            )
        )
        time.sleep(0.2)

    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "benchmark_report.json"
    report_path.write_text(
        json.dumps([asdict(r) for r in results], indent=2),
        encoding="utf-8",
    )
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Run 10% 1-epoch architecture benchmark.")
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("ml/data/processed/new_plant_diseases_augmented_splits.json"),
    )
    parser.add_argument(
        "--dataset-root",
        type=Path,
        default=Path("ml/data/raw/new_plant_diseases_augmented/source"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("ml/artifacts/benchmarks"),
    )
    parser.add_argument("--fraction", type=float, default=0.10)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--num-workers", type=int, default=0)
    parser.add_argument("--no-pretrained", action="store_true")
    args = parser.parse_args()

    results = run_architecture_benchmark(
        manifest_path=args.manifest,
        dataset_root=args.dataset_root,
        output_dir=args.output_dir,
        fraction=args.fraction,
        batch_size=args.batch_size,
        num_workers=args.num_workers,
        use_pretrained_backbone=not args.no_pretrained,
    )
    print(json.dumps([asdict(r) for r in results], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

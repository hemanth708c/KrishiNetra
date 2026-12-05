"""Full Phase 5 & 6 training, held-out test evaluation, charting, and model selection."""

from __future__ import annotations

import argparse
import json
import shutil
from dataclasses import asdict
from pathlib import Path
from typing import Any, Literal

from ml.evaluation.evaluate import (
    EvaluationReport,
    LatencyMetrics,
    compute_evaluation_report,
    measure_inference_latency,
    save_evaluation_report,
)
from ml.training.dataset import SplitResult, load_group_split_manifest
from ml.training.model import (
    IMAGENET_MEAN,
    IMAGENET_STD,
    build_classification_model,
    load_metadata_file,
    require_torch,
    resolve_device,
)
from ml.training.train import EpochMetrics, TrainingConfig, _SampleImageDataset, train_model


def _evaluate_on_test_split(
    *,
    architecture: str,
    model_name: str,
    model_version: str,
    weights_path: Path,
    split: SplitResult,
    dataset_root: Path,
    image_size: int = 224,
    batch_size: int = 32,
    device: str = "auto",
) -> tuple[EvaluationReport, LatencyMetrics, LatencyMetrics | None]:
    torch, _ = require_torch()
    from torch.utils.data import DataLoader

    resolved_device = resolve_device(device)
    class_labels = list(split.class_labels)
    label_to_idx = {label: idx for idx, label in enumerate(class_labels)}

    model = build_classification_model(
        architecture=architecture,
        num_classes=len(class_labels),
        use_pretrained_backbone=False,
    )
    state_dict = torch.load(weights_path, map_location=resolved_device, weights_only=True)
    model.load_state_dict(state_dict, strict=True)
    model.to(resolved_device)
    model.eval()

    test_dataset = _SampleImageDataset(
        list(split.test),
        dataset_root=dataset_root,
        image_size=image_size,
        label_to_idx=label_to_idx,
    )
    pin_memory = resolved_device.startswith("cuda")
    loader = DataLoader(
        test_dataset,
        batch_size=batch_size,
        shuffle=False,
        num_workers=0,
        pin_memory=pin_memory,
    )

    y_true: list[int] = []
    y_pred: list[int] = []
    y_conf: list[float] = []
    with torch.inference_mode():
        for inputs, targets in loader:
            inputs = inputs.to(resolved_device, non_blocking=pin_memory)
            logits = model(inputs)
            probs = torch.softmax(logits, dim=1)
            confs, preds = probs.max(dim=1)
            y_true.extend(int(t) for t in targets.tolist())
            y_pred.extend(int(p) for p in preds.tolist())
            y_conf.extend(float(c) for c in confs.tolist())

    report = compute_evaluation_report(
        model_name=model_name,
        model_version=model_version,
        class_labels=class_labels,
        y_true=y_true,
        y_pred=y_pred,
        y_conf=y_conf,
    )
    cpu_latency = measure_inference_latency(
        model,
        device="cpu",
        image_size=image_size,
        warmup_runs=5,
        timed_runs=30,
        weights_path=weights_path,
    )
    gpu_latency: LatencyMetrics | None = None
    if torch.cuda.is_available():
        gpu_latency = measure_inference_latency(
            model,
            device="cuda",
            image_size=image_size,
            warmup_runs=10,
            timed_runs=50,
            weights_path=weights_path,
        )
    return report, cpu_latency, gpu_latency


def _save_training_curves_png(
    history: list[EpochMetrics],
    architecture: str,
    output_path: Path,
) -> None:
    """Render training/val loss and validation accuracy chart using Pillow."""
    from PIL import Image, ImageDraw

    width, height = 960, 420
    img = Image.new("RGB", (width, height), (20, 22, 26))
    draw = ImageDraw.Draw(img)
    draw.text((24, 14), f"{architecture} - Training & Validation Curves", fill=(230, 195, 130))

    if not history:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        img.save(output_path)
        return

    def _plot_panel(
        x0: int,
        y0: int,
        pw: int,
        ph: int,
        title: str,
        series: list[tuple[str, list[float], tuple[int, int, int]]],
        y_min: float,
        y_max: float,
    ) -> None:
        draw.rectangle([x0, y0, x0 + pw, y0 + ph], outline=(75, 80, 90), width=1)
        draw.text((x0 + 8, y0 + 6), title, fill=(220, 224, 230))
        n = len(history)
        span_y = max(1e-6, y_max - y_min)
        for idx, (name, vals, color) in enumerate(series):
            draw.text((x0 + 8 + idx * 140, y0 + 24), name, fill=color)
            pts: list[tuple[int, int]] = []
            for i, v in enumerate(vals):
                px = x0 + 25 + int((pw - 50) * (i / max(1, n - 1)))
                norm_y = min(1.0, max(0.0, (v - y_min) / span_y))
                py = y0 + ph - 25 - int((ph - 70) * norm_y)
                pts.append((px, py))
            if len(pts) >= 2:
                draw.line(pts, fill=color, width=3)
            for px, py in pts:
                draw.ellipse([px - 4, py - 4, px + 4, py + 4], fill=color)

    max_loss = max(max(e.train_loss for e in history), max(e.val_loss for e in history), 0.1)
    _plot_panel(
        24,
        48,
        440,
        340,
        "Loss (Train vs Val)",
        [
            ("Train Loss", [e.train_loss for e in history], (212, 165, 92)),
            ("Val Loss", [e.val_loss for e in history], (98, 185, 224)),
        ],
        0.0,
        max_loss * 1.1,
    )
    _plot_panel(
        496,
        48,
        440,
        340,
        "Validation Accuracy",
        [("Val Acc", [e.val_accuracy for e in history], (116, 204, 134))],
        0.0,
        1.0,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path)


def _save_confusion_matrix_png(
    matrix: list[list[int]],
    architecture: str,
    output_path: Path,
) -> None:
    """Render a 38x38 confusion matrix heatmap PNG using Pillow."""
    from PIL import Image, ImageDraw

    n = len(matrix)
    cell = 16
    margin_top = 40
    margin_left = 24
    size_w = margin_left * 2 + n * cell
    size_h = margin_top + 24 + n * cell
    img = Image.new("RGB", (size_w, size_h), (20, 22, 26))
    draw = ImageDraw.Draw(img)
    draw.text((24, 12), f"{architecture} - 38x38 Test Confusion Matrix", fill=(230, 195, 130))

    for r in range(n):
        row_sum = max(1, sum(matrix[r]))
        for c in range(n):
            frac = matrix[r][c] / row_sum
            if r == c:
                color = (20, int(45 + 185 * frac), int(35 + 115 * frac))
            elif matrix[r][c] > 0:
                intensity = min(1.0, frac * 3.0)
                color = (int(60 + 180 * intensity), 35, 35)
            else:
                color = (28, 31, 36)
            x0 = margin_left + c * cell
            y0 = margin_top + r * cell
            draw.rectangle([x0, y0, x0 + cell - 1, y0 + cell - 1], fill=color)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path)


def run_full_training_and_evaluation(
    *,
    manifest_path: Path,
    dataset_root: Path,
    runs_dir: Path,
    eval_dir: Path,
    selected_dir: Path,
    architectures: tuple[Literal["resnet50", "efficientnet_b0"], ...] = (
        "resnet50",
        "efficientnet_b0",
    ),
    epochs: int = 6,
    batch_size: int = 16,
    learning_rate: float = 1e-4,
    seed: int = 42,
) -> dict[str, Any]:
    """Train, evaluate on held-out test set, compare, and select the final model."""
    torch, _ = require_torch()
    split = load_group_split_manifest(manifest_path)
    comparison: list[dict[str, Any]] = []

    for arch in architectures:
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

        arch_dir = runs_dir / arch
        model_name = f"krishinetra-{arch}"
        model_version = "1.0.0"

        summary = train_model(
            TrainingConfig(
                dataset_root=dataset_root,
                artifact_dir=arch_dir,
                model_name=model_name,
                model_version=model_version,
                architecture=arch,
                task="disease",
                image_size=224,
                batch_size=batch_size,
                learning_rate=learning_rate,
                epochs=epochs,
                seed=seed,
                device="auto",
                use_pretrained_backbone=True,
                confidence_threshold=0.70,
                use_amp=True,
                num_workers=0,
                oom_min_batch_size=4,
                early_stopping_patience=2,
                use_cosine_scheduler=True,
            ),
            split,
        )

        history_payload = {
            "architecture": arch,
            "manifest_path": str(manifest_path),
            "dataset_root": str(dataset_root),
            "seed": seed,
            "image_size": 224,
            "normalization_mean": IMAGENET_MEAN,
            "normalization_std": IMAGENET_STD,
            "optimizer": "AdamW",
            "learning_rate": learning_rate,
            "scheduler": "CosineAnnealingLR",
            "loss": "CrossEntropyLoss",
            "batch_size": batch_size,
            "best_epoch": summary.best_epoch,
            "best_val_loss": summary.best_val_loss,
            "best_val_accuracy": summary.best_val_accuracy,
            "history": [asdict(ep) for ep in summary.history],
        }
        (arch_dir / "training_history.json").write_text(
            json.dumps(history_payload, indent=2),
            encoding="utf-8",
        )

        report, cpu_latency, gpu_latency = _evaluate_on_test_split(
            architecture=arch,
            model_name=model_name,
            model_version=model_version,
            weights_path=summary.weights_path,
            split=split,
            dataset_root=dataset_root,
        )
        save_evaluation_report(report, eval_dir / f"{arch}_test_eval.json")
        _save_training_curves_png(summary.history, arch, eval_dir / f"{arch}_training_curves.png")
        _save_confusion_matrix_png(
            report.confusion_matrix,
            arch,
            eval_dir / f"{arch}_confusion_matrix.png",
        )

        meta_raw = json.loads(summary.metadata_path.read_text(encoding="utf-8"))
        meta_raw["calibration_evaluated"] = True
        summary.metadata_path.write_text(json.dumps(meta_raw, indent=2), encoding="utf-8")
        _ = load_metadata_file(summary.metadata_path)

        peak_vram = max((ep.peak_gpu_memory_mb or 0.0) for ep in summary.history)
        total_train_sec = round(sum((ep.duration_seconds or 0.0) for ep in summary.history), 2)
        comparison.append(
            {
                "architecture": arch,
                "best_epoch": summary.best_epoch,
                "best_val_loss": summary.best_val_loss,
                "best_val_accuracy": summary.best_val_accuracy,
                "total_train_seconds": total_train_sec,
                "peak_gpu_memory_mb": round(peak_vram, 2),
                "test_accuracy": report.accuracy,
                "test_macro_precision": report.macro_precision,
                "test_macro_recall": report.macro_recall,
                "test_macro_f1": report.macro_f1,
                "test_weighted_f1": report.weighted_f1,
                "test_ece": report.expected_calibration_error,
                "cpu_latency": asdict(cpu_latency),
                "gpu_latency": asdict(gpu_latency) if gpu_latency else None,
                "weights_path": str(summary.weights_path),
                "metadata_path": str(summary.metadata_path),
            }
        )

    winner = max(
        comparison,
        key=lambda item: (
            item["test_macro_f1"],
            item["test_accuracy"],
            -item["test_ece"],
            -(item["cpu_latency"]["p50_ms"]),
        ),
    )

    selected_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(winner["weights_path"], selected_dir / "model.pt")
    shutil.copy2(winner["metadata_path"], selected_dir / "metadata.json")
    selection_payload = {
        "selected_architecture": winner["architecture"],
        "selection_criteria": [
            "held_out_test_macro_f1",
            "held_out_test_accuracy",
            "expected_calibration_error",
            "cpu_gpu_inference_latency",
        ],
        "selected_metrics": winner,
        "candidates": comparison,
    }
    eval_dir.mkdir(parents=True, exist_ok=True)
    (eval_dir / "model_comparison_report.json").write_text(
        json.dumps(selection_payload, indent=2),
        encoding="utf-8",
    )
    (selected_dir / "selection_report.json").write_text(
        json.dumps(selection_payload, indent=2),
        encoding="utf-8",
    )
    return selection_payload


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run full Phase 5 & 6 training and held-out test evaluation.",
    )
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
    parser.add_argument("--runs-dir", type=Path, default=Path("ml/artifacts/runs"))
    parser.add_argument("--eval-dir", type=Path, default=Path("ml/artifacts/evaluation"))
    parser.add_argument("--selected-dir", type=Path, default=Path("ml/artifacts/selected_model"))
    parser.add_argument("--epochs", type=int, default=6)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--learning-rate", type=float, default=1e-4)
    args = parser.parse_args()

    payload = run_full_training_and_evaluation(
        manifest_path=args.manifest,
        dataset_root=args.dataset_root,
        runs_dir=args.runs_dir,
        eval_dir=args.eval_dir,
        selected_dir=args.selected_dir,
        epochs=args.epochs,
        batch_size=args.batch_size,
        learning_rate=args.learning_rate,
    )
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

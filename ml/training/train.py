"""Offline PyTorch training pipeline; never imported or invoked during API requests."""

from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from ml.training.dataset import DatasetSample, SplitResult
from ml.training.model import (
    IMAGENET_MEAN,
    IMAGENET_STD,
    ModelArtifactMetadata,
    build_classification_model,
    require_torch,
    resolve_device,
)

from krishinetra_api.services.preprocessing import preprocess_image_bytes

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TrainingConfig:
    """Configurable offline training hyperparameters."""

    dataset_root: Path
    artifact_dir: Path
    model_name: str = "krishinetra-disease-classifier"
    model_version: str = "0.1.0"
    architecture: Literal[
        "mobilenet_v3_small",
        "resnet18",
        "resnet50",
        "efficientnet_b0",
    ] = "efficientnet_b0"
    task: Literal["disease", "pest"] = "disease"
    image_size: int = 224
    batch_size: int = 16
    learning_rate: float = 1e-4
    epochs: int = 10
    seed: int = 42
    device: str = "auto"
    use_pretrained_backbone: bool = True
    confidence_threshold: float = 0.70
    use_amp: bool = True
    num_workers: int = 0
    oom_min_batch_size: int = 4
    early_stopping_patience: int | None = None
    use_cosine_scheduler: bool = False


@dataclass(frozen=True)
class EpochMetrics:
    epoch: int
    train_loss: float
    val_loss: float
    val_accuracy: float
    duration_seconds: float | None = None
    throughput_imgs_per_sec: float | None = None
    peak_gpu_memory_mb: float | None = None
    effective_batch_size: int | None = None


@dataclass(frozen=True)
class TrainingSummary:
    best_epoch: int
    best_val_loss: float
    best_val_accuracy: float
    history: list[EpochMetrics]
    weights_path: Path
    metadata_path: Path


class _SampleImageDataset:
    """PyTorch-compatible map-style dataset using fast Pillow/torchvision transforms."""

    def __init__(
        self,
        samples: list[DatasetSample],
        *,
        dataset_root: Path,
        image_size: int,
        label_to_idx: dict[str, int],
    ) -> None:
        self.samples = samples
        self.dataset_root = dataset_root
        self.image_size = image_size
        self.label_to_idx = label_to_idx
        self._transform: Any = None
        self._pil_image: Any = None
        try:
            from PIL import Image
            from torchvision import transforms

            self._pil_image = Image
            self._transform = transforms.Compose(
                [
                    transforms.Resize(
                        (image_size, image_size),
                        interpolation=transforms.InterpolationMode.BILINEAR,
                    ),
                    transforms.ToTensor(),
                    transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
                ]
            )
        except ImportError:
            pass

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, index: int) -> tuple[Any, int]:
        sample = self.samples[index]
        image_path = self.dataset_root / sample.relative_path
        if self._pil_image is not None and self._transform is not None:
            with self._pil_image.open(image_path) as img:
                tensor = self._transform(img.convert("RGB"))
            return tensor, self.label_to_idx[sample.class_label]

        raw = image_path.read_bytes()
        preprocessed = preprocess_image_bytes(
            raw,
            image_size=self.image_size,
            mean=IMAGENET_MEAN,
            std=IMAGENET_STD,
        )
        return preprocessed.to_torch().squeeze(0), self.label_to_idx[sample.class_label]


def _is_cuda_oom(exc: BaseException) -> bool:
    return "out of memory" in str(exc).lower()


def _run_epoch_pass(
    *,
    torch: Any,
    model: Any,
    criterion: Any,
    optimizer: Any,
    scaler: Any,
    train_dataset: _SampleImageDataset,
    val_dataset: _SampleImageDataset,
    batch_size: int,
    num_workers: int,
    device: str,
    amp_enabled: bool,
    seed: int,
    epoch: int,
) -> tuple[float, float, float, float, float, float]:
    from torch.utils.data import DataLoader

    generator = torch.Generator()
    generator.manual_seed(seed + epoch)
    pin_memory = device.startswith("cuda")

    train_loader = DataLoader(
        train_dataset,
        batch_size=batch_size,
        shuffle=True,
        num_workers=num_workers,
        pin_memory=pin_memory,
        generator=generator,
    )
    val_loader = DataLoader(
        val_dataset,
        batch_size=batch_size,
        shuffle=False,
        num_workers=num_workers,
        pin_memory=pin_memory,
    )

    if device.startswith("cuda"):
        torch.cuda.reset_peak_memory_stats()

    epoch_start = time.perf_counter()
    model.train()
    running_loss = 0.0
    total_train = 0

    for inputs, targets in train_loader:
        inputs = inputs.to(device, non_blocking=pin_memory)
        targets = targets.to(device, non_blocking=pin_memory)

        optimizer.zero_grad(set_to_none=True)
        with torch.amp.autocast("cuda", enabled=amp_enabled):
            logits = model(inputs)
            loss = criterion(logits, targets)

        if amp_enabled:
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
        else:
            loss.backward()
            optimizer.step()

        batch_len = int(targets.size(0))
        running_loss += float(loss.item()) * batch_len
        total_train += batch_len

    train_loss = running_loss / max(1, total_train)

    model.eval()
    val_loss_sum = 0.0
    correct = 0
    total_val = 0
    with torch.inference_mode():
        for inputs, targets in val_loader:
            inputs = inputs.to(device, non_blocking=pin_memory)
            targets = targets.to(device, non_blocking=pin_memory)
            with torch.amp.autocast("cuda", enabled=amp_enabled):
                logits = model(inputs)
                loss = criterion(logits, targets)
            batch_len = int(targets.size(0))
            val_loss_sum += float(loss.item()) * batch_len
            preds = logits.argmax(dim=1)
            correct += int((preds == targets).sum().item())
            total_val += batch_len

    if device.startswith("cuda"):
        torch.cuda.synchronize()
    duration = time.perf_counter() - epoch_start
    throughput = total_train / max(duration, 1e-6)
    peak_mem_mb = (
        torch.cuda.max_memory_allocated() / (1024 * 1024) if device.startswith("cuda") else 0.0
    )
    val_loss = val_loss_sum / max(1, total_val)
    val_acc = correct / max(1, total_val)
    return train_loss, val_loss, val_acc, duration, throughput, peak_mem_mb


def train_model(config: TrainingConfig, split: SplitResult) -> TrainingSummary:
    """Train a transfer-learning model using fixed seeds, AMP, and OOM fallback."""
    torch, _ = require_torch()
    random.seed(config.seed)
    torch.manual_seed(config.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(config.seed)

    device = resolve_device(config.device)
    amp_enabled = bool(config.use_amp and device.startswith("cuda"))
    class_labels = tuple(split.class_labels)
    label_to_idx = {label: idx for idx, label in enumerate(class_labels)}

    model = build_classification_model(
        architecture=config.architecture,
        num_classes=len(class_labels),
        use_pretrained_backbone=config.use_pretrained_backbone,
    ).to(device)
    criterion = torch.nn.CrossEntropyLoss()
    optimizer = torch.optim.AdamW(model.parameters(), lr=config.learning_rate)
    scheduler = (
        torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, config.epochs))
        if config.use_cosine_scheduler
        else None
    )
    scaler = torch.amp.GradScaler("cuda", enabled=amp_enabled)

    train_dataset = _SampleImageDataset(
        list(split.train),
        dataset_root=config.dataset_root,
        image_size=config.image_size,
        label_to_idx=label_to_idx,
    )
    val_dataset = _SampleImageDataset(
        list(split.val),
        dataset_root=config.dataset_root,
        image_size=config.image_size,
        label_to_idx=label_to_idx,
    )

    config.artifact_dir.mkdir(parents=True, exist_ok=True)
    weights_path = config.artifact_dir / "model.pt"
    metadata_path = config.artifact_dir / "metadata.json"

    best_val_loss = float("inf")
    best_val_acc = 0.0
    best_epoch = 0
    epochs_without_improvement = 0
    history: list[EpochMetrics] = []
    current_batch_size = config.batch_size

    for epoch in range(1, config.epochs + 1):
        while True:
            try:
                (
                    train_loss,
                    val_loss,
                    val_acc,
                    duration,
                    throughput,
                    peak_mem_mb,
                ) = _run_epoch_pass(
                    torch=torch,
                    model=model,
                    criterion=criterion,
                    optimizer=optimizer,
                    scaler=scaler,
                    train_dataset=train_dataset,
                    val_dataset=val_dataset,
                    batch_size=current_batch_size,
                    num_workers=config.num_workers,
                    device=device,
                    amp_enabled=amp_enabled,
                    seed=config.seed,
                    epoch=epoch,
                )
                break
            except RuntimeError as exc:
                if not (_is_cuda_oom(exc) and current_batch_size > config.oom_min_batch_size):
                    raise
                if device.startswith("cuda"):
                    torch.cuda.empty_cache()
                next_batch_size = max(config.oom_min_batch_size, current_batch_size // 2)
                logger.warning(
                    "CUDA OOM at batch_size=%d; retrying with batch_size=%d",
                    current_batch_size,
                    next_batch_size,
                )
                current_batch_size = next_batch_size

        history.append(
            EpochMetrics(
                epoch=epoch,
                train_loss=round(train_loss, 6),
                val_loss=round(val_loss, 6),
                val_accuracy=round(val_acc, 6),
                duration_seconds=round(duration, 3),
                throughput_imgs_per_sec=round(throughput, 2),
                peak_gpu_memory_mb=round(peak_mem_mb, 2),
                effective_batch_size=current_batch_size,
            )
        )
        logger.info(
            "epoch=%d batch_size=%d train_loss=%.4f val_loss=%.4f val_accuracy=%.4f "
            "duration=%.2fs throughput=%.1f img/s peak_vram=%.1fMB",
            epoch,
            current_batch_size,
            train_loss,
            val_loss,
            val_acc,
            duration,
            throughput,
            peak_mem_mb,
        )

        if val_loss < best_val_loss:
            best_val_loss = val_loss
            best_val_acc = val_acc
            best_epoch = epoch
            epochs_without_improvement = 0
            torch.save(model.state_dict(), weights_path)
        else:
            epochs_without_improvement += 1

        if scheduler is not None:
            scheduler.step()

        if (
            config.early_stopping_patience is not None
            and epochs_without_improvement >= config.early_stopping_patience
        ):
            logger.info(
                "Early stopping triggered at epoch=%d (patience=%d)",
                epoch,
                config.early_stopping_patience,
            )
            break

    class_to_crop = {}
    class_to_disease = {}
    for sample in split.train + split.val + split.test:
        class_to_crop[sample.class_label] = sample.crop_code
        class_to_disease[sample.class_label] = sample.disease_label

    metadata = ModelArtifactMetadata(
        model_name=config.model_name,
        model_version=config.model_version,
        architecture=config.architecture,
        task=config.task,
        image_size=config.image_size,
        normalization_mean=IMAGENET_MEAN,
        normalization_std=IMAGENET_STD,
        supported_crops=tuple(sorted(set(class_to_crop.values()))),
        class_labels=class_labels,
        class_to_crop=class_to_crop,
        class_to_disease=class_to_disease,
        confidence_threshold=config.confidence_threshold,
        calibration_evaluated=False,
        created_at=datetime.now(UTC).isoformat(),
    )
    metadata_path.write_text(metadata.to_json(), encoding="utf-8")

    return TrainingSummary(
        best_epoch=best_epoch,
        best_val_loss=round(best_val_loss, 6),
        best_val_accuracy=round(best_val_acc, 6),
        history=history,
        weights_path=weights_path,
        metadata_path=metadata_path,
    )

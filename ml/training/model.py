"""PyTorch transfer-learning model builder and versioned metadata contract."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

SUPPORTED_ARCHITECTURES = ("mobilenet_v3_small", "resnet18", "resnet50", "efficientnet_b0")
IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


class MLDependencyError(RuntimeError):
    """Raised when optional PyTorch/torchvision ML dependencies are unavailable."""


class ModelMetadataError(ValueError):
    """Raised when model metadata is missing, malformed, or incompatible."""


@dataclass(frozen=True)
class ModelArtifactMetadata:
    """Validated metadata stored alongside model weights."""

    model_name: str
    model_version: str
    architecture: Literal["mobilenet_v3_small", "resnet18", "resnet50", "efficientnet_b0"]
    task: Literal["disease", "pest"]
    image_size: int
    normalization_mean: tuple[float, float, float]
    normalization_std: tuple[float, float, float]
    supported_crops: tuple[str, ...]
    class_labels: tuple[str, ...]
    class_to_crop: dict[str, str]
    class_to_disease: dict[str, str]
    confidence_threshold: float
    calibration_evaluated: bool
    created_at: str

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> ModelArtifactMetadata:
        try:
            arch = payload["architecture"]
            if arch not in SUPPORTED_ARCHITECTURES:
                raise ModelMetadataError(f"Unsupported architecture: {arch!r}")
            task = payload["task"]
            if task not in ("disease", "pest"):
                raise ModelMetadataError(f"Unsupported task: {task!r}")
            image_size = int(payload["image_size"])
            if image_size < 32 or image_size > 1024:
                raise ModelMetadataError("Invalid image_size in metadata.")
            mean = tuple(float(v) for v in payload["normalization_mean"])
            std = tuple(float(v) for v in payload["normalization_std"])
            if len(mean) != 3 or len(std) != 3 or any(v <= 0 for v in std):
                raise ModelMetadataError("Invalid normalization parameters in metadata.")
            class_labels = tuple(str(v) for v in payload["class_labels"])
            if not class_labels or len(set(class_labels)) != len(class_labels):
                raise ModelMetadataError("class_labels must be non-empty and unique.")
            supported_crops = tuple(str(v) for v in payload["supported_crops"])
            if not supported_crops:
                raise ModelMetadataError("supported_crops must not be empty.")
            class_to_crop = {str(k): str(v) for k, v in payload["class_to_crop"].items()}
            class_to_disease = {str(k): str(v) for k, v in payload["class_to_disease"].items()}
            if set(class_to_crop) != set(class_labels) or set(class_to_disease) != set(
                class_labels
            ):
                raise ModelMetadataError(
                    "class_to_crop and class_to_disease must cover all class_labels."
                )
            threshold = float(payload.get("confidence_threshold", 0.7))
            if threshold < 0.0 or threshold > 1.0:
                raise ModelMetadataError("confidence_threshold must be between 0 and 1.")
            return cls(
                model_name=str(payload["model_name"]),
                model_version=str(payload["model_version"]),
                architecture=arch,
                task=task,
                image_size=image_size,
                normalization_mean=(mean[0], mean[1], mean[2]),
                normalization_std=(std[0], std[1], std[2]),
                supported_crops=supported_crops,
                class_labels=class_labels,
                class_to_crop=class_to_crop,
                class_to_disease=class_to_disease,
                confidence_threshold=threshold,
                calibration_evaluated=bool(payload.get("calibration_evaluated", False)),
                created_at=str(payload.get("created_at") or datetime.now(UTC).isoformat()),
            )
        except (KeyError, TypeError, ValueError) as exc:
            if isinstance(exc, ModelMetadataError):
                raise
            raise ModelMetadataError("Malformed model metadata.") from exc


def load_metadata_file(metadata_path: Path) -> ModelArtifactMetadata:
    """Read and strictly validate a metadata.json file."""
    if not metadata_path.is_file():
        raise ModelMetadataError(f"Model metadata file not found: {metadata_path}")
    try:
        raw = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ModelMetadataError("Unable to parse model metadata JSON.") from exc
    if not isinstance(raw, dict):
        raise ModelMetadataError("Model metadata JSON must be an object.")
    return ModelArtifactMetadata.from_dict(raw)


def require_torch() -> tuple[Any, Any]:
    """Import torch and torchvision lazily; fail clearly if not installed."""
    try:
        import torch
        import torchvision.models as tv_models
    except ImportError as exc:
        raise MLDependencyError(
            "PyTorch and torchvision are required for model training or PyTorch inference."
        ) from exc
    return torch, tv_models


def resolve_device(requested: str = "auto") -> str:
    """Resolve CPU or optional CUDA device without requiring GPU hardware."""
    torch, _ = require_torch()
    if requested == "auto":
        return "cuda" if torch.cuda.is_available() else "cpu"
    if requested.startswith("cuda") and not torch.cuda.is_available():
        raise RuntimeError("CUDA device requested, but CUDA is unavailable.")
    return requested


def build_classification_model(
    *,
    architecture: str,
    num_classes: int,
    use_pretrained_backbone: bool = False,
) -> Any:
    """Build a supported PyTorch transfer-learning classification network."""
    if num_classes < 2:
        raise ValueError("num_classes must be at least 2.")
    torch, tv_models = require_torch()
    nn = torch.nn

    if architecture == "mobilenet_v3_small":
        weights = tv_models.MobileNet_V3_Small_Weights.DEFAULT if use_pretrained_backbone else None
        model = tv_models.mobilenet_v3_small(weights=weights)
        in_features = model.classifier[-1].in_features
        model.classifier[-1] = nn.Linear(in_features, num_classes)
        return model

    if architecture == "resnet18":
        weights = tv_models.ResNet18_Weights.DEFAULT if use_pretrained_backbone else None
        model = tv_models.resnet18(weights=weights)
        model.fc = nn.Linear(model.fc.in_features, num_classes)
        return model

    if architecture == "resnet50":
        weights = tv_models.ResNet50_Weights.DEFAULT if use_pretrained_backbone else None
        model = tv_models.resnet50(weights=weights)
        model.fc = nn.Linear(model.fc.in_features, num_classes)
        return model

    if architecture == "efficientnet_b0":
        weights = tv_models.EfficientNet_B0_Weights.DEFAULT if use_pretrained_backbone else None
        model = tv_models.efficientnet_b0(weights=weights)
        in_features = model.classifier[-1].in_features
        model.classifier[-1] = nn.Linear(in_features, num_classes)
        return model

    raise ValueError(f"Unsupported architecture: {architecture!r}")

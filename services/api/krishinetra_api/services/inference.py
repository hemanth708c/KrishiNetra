"""Reusable model loading and crop disease inference service."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol, runtime_checkable

from ml.training.model import (
    MLDependencyError,
    ModelArtifactMetadata,
    ModelMetadataError,
    build_classification_model,
    load_metadata_file,
    require_torch,
    resolve_device,
)

from krishinetra_api.core.config import ModelInferenceSettings
from krishinetra_api.services.preprocessing import (
    DEFAULT_IMAGE_SIZE,
    IMAGENET_MEAN,
    IMAGENET_STD,
    PreprocessedImage,
)

logger = logging.getLogger(__name__)


class ModelUnavailableError(RuntimeError):
    """Raised when no trained model artifact is loaded or available."""


class IncompatibleModelMetadataError(RuntimeError):
    """Raised when model weights and metadata fail compatibility validation."""


class UnsupportedCropForModelError(ValueError):
    """Raised when the report's crop is not supported by the loaded model."""


class UnsupportedTaskForModelError(ValueError):
    """Raised when the report's submission type does not match the model task."""


@dataclass(frozen=True)
class RankedClassProbability:
    class_label: str
    crop_code: str
    disease_name: str
    probability: float


@dataclass(frozen=True)
class InferenceOutput:
    """Structured prediction output produced by a classifier."""

    model_name: str
    model_version: str
    task: str
    predicted_class: str
    crop_code: str
    disease_name: str | None
    top_candidate_class: str
    confidence: float
    confidence_threshold: float
    is_uncertain: bool
    is_calibrated: bool
    ranked_probabilities: tuple[RankedClassProbability, ...]
    detected_crop_code: str = ""
    crop_mismatch: bool = False
    detected_condition_kind: Literal["disease", "pest", "healthy", "uncertain"] = "disease"


@runtime_checkable
class CropDiseaseClassifier(Protocol):
    """Interface for loaded disease classifiers (real PyTorch or test double)."""

    @property
    def metadata(self) -> ModelArtifactMetadata: ...

    def predict(
        self,
        preprocessed: PreprocessedImage,
        *,
        crop_code: str,
        submission_type: str,
        confidence_threshold: float,
    ) -> InferenceOutput: ...


def build_inference_output(
    *,
    metadata: ModelArtifactMetadata,
    probabilities: list[float],
    crop_code: str,
    submission_type: str,
    confidence_threshold: float,
) -> InferenceOutput:
    """Validate crop/task compatibility, rank probabilities, and apply uncertainty gate."""
    normalized_crop = crop_code.strip().casefold()
    supported = {c.strip().casefold() for c in metadata.supported_crops}
    if normalized_crop not in supported:
        raise UnsupportedCropForModelError(
            f"Crop '{crop_code}' is not supported by the active model."
        )
    if submission_type != metadata.task:
        raise UnsupportedTaskForModelError(
            f"Active model supports '{metadata.task}' classification, not '{submission_type}'."
        )
    if len(probabilities) != len(metadata.class_labels):
        raise IncompatibleModelMetadataError(
            "Model output class count does not match metadata class_labels."
        )

    ranked = sorted(
        (
            RankedClassProbability(
                class_label=label,
                crop_code=metadata.class_to_crop[label],
                disease_name=metadata.class_to_disease[label],
                probability=round(float(prob), 6),
            )
            for label, prob in zip(metadata.class_labels, probabilities, strict=True)
        ),
        key=lambda item: item.probability,
        reverse=True,
    )
    top = ranked[0]
    is_uncertain = top.probability < confidence_threshold
    detected_crop_code = top.crop_code.strip().casefold()
    crop_mismatch = (not is_uncertain) and (detected_crop_code != normalized_crop)
    if is_uncertain:
        condition_kind: Literal["disease", "pest", "healthy", "uncertain"] = "uncertain"
        predicted_class = "uncertain"
        disease_name: str | None = None
    elif crop_mismatch:
        condition_kind = (
            "healthy"
            if top.disease_name == "healthy"
            else ("pest" if "spider_mite" in top.class_label else "disease")
        )
        predicted_class = "crop_mismatch"
        disease_name = None
    elif top.disease_name == "healthy":
        condition_kind = "healthy"
        predicted_class = top.class_label
        disease_name = top.disease_name
    elif "spider_mite" in top.class_label:
        condition_kind = "pest"
        predicted_class = top.class_label
        disease_name = top.disease_name
    else:
        condition_kind = "disease"
        predicted_class = top.class_label
        disease_name = top.disease_name

    return InferenceOutput(
        model_name=metadata.model_name,
        model_version=metadata.model_version,
        task=metadata.task,
        predicted_class=predicted_class,
        crop_code=crop_code,
        disease_name=disease_name,
        top_candidate_class=top.class_label,
        confidence=round(top.probability, 4),
        confidence_threshold=confidence_threshold,
        is_uncertain=is_uncertain,
        is_calibrated=metadata.calibration_evaluated,
        ranked_probabilities=tuple(ranked),
        detected_crop_code=top.crop_code,
        crop_mismatch=crop_mismatch,
        detected_condition_kind=condition_kind,
    )


class PyTorchDiseaseClassifier:
    """Loaded PyTorch classifier kept in eval/inference mode for the app lifecycle."""

    def __init__(
        self,
        *,
        artifact_dir: Path,
        weights_filename: str = "model.pt",
        metadata_filename: str = "metadata.json",
        device: str = "auto",
    ) -> None:
        torch, _ = require_torch()
        resolved_dir = artifact_dir.resolve()
        metadata_path = resolved_dir / metadata_filename
        weights_path = resolved_dir / weights_filename

        try:
            self._metadata = load_metadata_file(metadata_path)
        except ModelMetadataError as exc:
            raise IncompatibleModelMetadataError(str(exc)) from exc

        if not weights_path.is_file():
            raise ModelUnavailableError(f"Model weights file not found: {weights_path}")

        self._device = resolve_device(device)
        model = build_classification_model(
            architecture=self._metadata.architecture,
            num_classes=len(self._metadata.class_labels),
            use_pretrained_backbone=False,
        )
        try:
            state_dict = torch.load(weights_path, map_location=self._device, weights_only=True)
            model.load_state_dict(state_dict, strict=True)
        except Exception as exc:
            raise IncompatibleModelMetadataError(
                "Model weights are incompatible with metadata or corrupt."
            ) from exc

        model.to(self._device)
        model.eval()
        self._model = model
        self._torch = torch

    @property
    def metadata(self) -> ModelArtifactMetadata:
        return self._metadata

    def predict(
        self,
        preprocessed: PreprocessedImage,
        *,
        crop_code: str,
        submission_type: str,
        confidence_threshold: float,
    ) -> InferenceOutput:
        expected_shape = (1, 3, self._metadata.image_size, self._metadata.image_size)
        if preprocessed.shape != expected_shape:
            raise IncompatibleModelMetadataError(
                f"Expected tensor shape {expected_shape}, received {preprocessed.shape}."
            )
        tensor = preprocessed.to_torch().to(self._device)
        with self._torch.inference_mode():
            logits = self._model(tensor)
            probs_tensor = self._torch.softmax(logits, dim=1).squeeze(0).detach().cpu()
            probabilities = [float(p) for p in probs_tensor.tolist()]
        return build_inference_output(
            metadata=self._metadata,
            probabilities=probabilities,
            crop_code=crop_code,
            submission_type=submission_type,
            confidence_threshold=confidence_threshold,
        )


def preprocessing_params_for_classifier(
    classifier: CropDiseaseClassifier | None,
) -> tuple[int, tuple[float, float, float], tuple[float, float, float]]:
    if classifier is None:
        return DEFAULT_IMAGE_SIZE, IMAGENET_MEAN, IMAGENET_STD
    meta = classifier.metadata
    return meta.image_size, meta.normalization_mean, meta.normalization_std


def load_classifier_from_settings(
    settings: ModelInferenceSettings,
) -> CropDiseaseClassifier | None:
    """Attempt once at startup to load configured model weights; return None if absent."""
    if settings.artifact_dir is None:
        return None
    try:
        return PyTorchDiseaseClassifier(
            artifact_dir=settings.artifact_dir,
            weights_filename=settings.weights_filename,
            metadata_filename=settings.metadata_filename,
            device=settings.device,
        )
    except (
        MLDependencyError,
        ModelUnavailableError,
        IncompatibleModelMetadataError,
        OSError,
    ) as exc:
        logger.warning("Disease classifier not loaded (%s); predictions will return 503.", exc)
        return None

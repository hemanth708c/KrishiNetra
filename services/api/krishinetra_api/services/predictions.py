"""Prediction orchestration, persistence, and history retrieval."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from krishinetra_api.db.session import write_transaction
from krishinetra_api.models.crop import Crop
from krishinetra_api.models.prediction import Prediction
from krishinetra_api.models.report import Report
from krishinetra_api.services.crops import validate_crop_selection
from krishinetra_api.services.inference import (
    CropDiseaseClassifier,
    InferenceOutput,
    ModelUnavailableError,
    UnsupportedCropForModelError,
    UnsupportedTaskForModelError,
    preprocessing_params_for_classifier,
)
from krishinetra_api.services.preprocessing import preprocess_image_bytes
from krishinetra_api.services.recommendations import PRELIMINARY_DISCLAIMER, get_recommendations
from krishinetra_api.services.reports import ReportImageNotFound, get_farmer_report
from krishinetra_api.services.severity import SeverityAssessor, UnavailableSeverityAssessor
from krishinetra_api.services.storage import ImageStorage, StoredObjectNotFound


class ReportHasNoImageError(Exception):
    """Raised when prediction is requested for a report without an uploaded image."""


class PredictionNotFound(Exception):
    """Raised when no prediction exists for an owned report."""


@dataclass(frozen=True)
class PreparedPredictionInput:
    """Validated report, crop, image bytes, and optional cached completed run."""

    report: Report
    crop: Crop
    image_bytes: bytes | None
    existing_prediction: Prediction | None


def prepare_prediction_input(
    session: Session,
    *,
    storage: ImageStorage,
    classifier: CropDiseaseClassifier | None,
    report_id: UUID,
    user_id: UUID,
) -> PreparedPredictionInput:
    """Validate ownership, image presence, crop/model compatibility, and existing run."""
    report = get_farmer_report(session, report_id=report_id, user_id=user_id)
    if report.image_storage_key is None:
        raise ReportHasNoImageError("Report must have an uploaded image before prediction.")
    if classifier is None:
        raise ModelUnavailableError("Disease classification model is currently unavailable.")

    crop, _ = validate_crop_selection(
        session,
        crop_id=report.crop_id,
        crop_variety_id=report.crop_variety_id,
    )

    meta = classifier.metadata
    supported_crops = {c.strip().casefold() for c in meta.supported_crops}
    if crop.code.strip().casefold() not in supported_crops:
        raise UnsupportedCropForModelError(
            f"Crop '{crop.code}' is not supported by the active model."
        )
    if report.submission_type != meta.task:
        raise UnsupportedTaskForModelError(
            f"Active model supports '{meta.task}' classification, not '{report.submission_type}'."
        )

    existing = session.scalar(
        select(Prediction).where(
            Prediction.report_id == report.id,
            Prediction.task == report.submission_type,
            Prediction.model_name == meta.model_name,
            Prediction.model_version == meta.model_version,
        )
    )
    if existing is not None and existing.status == "completed":
        return PreparedPredictionInput(
            report=report,
            crop=crop,
            image_bytes=None,
            existing_prediction=existing,
        )

    try:
        image_bytes = storage.get_bytes(key=report.image_storage_key)
    except StoredObjectNotFound:
        raise ReportImageNotFound("Stored report image is unavailable.") from None

    return PreparedPredictionInput(
        report=report,
        crop=crop,
        image_bytes=image_bytes,
        existing_prediction=existing,
    )


def execute_inference_pipeline(
    *,
    classifier: CropDiseaseClassifier,
    image_bytes: bytes,
    crop_code: str,
    submission_type: str,
    confidence_threshold: float,
    severity_assessor: SeverityAssessor | None = None,
) -> tuple[InferenceOutput, dict[str, object]]:
    """Run preprocessing, model inference, severity assessment, and recommendations."""
    image_size, mean, std = preprocessing_params_for_classifier(classifier)
    preprocessed = preprocess_image_bytes(image_bytes, image_size=image_size, mean=mean, std=std)
    output = classifier.predict(
        preprocessed,
        crop_code=crop_code,
        submission_type=submission_type,
        confidence_threshold=confidence_threshold,
    )
    assessor = severity_assessor or UnavailableSeverityAssessor()
    severity = assessor.assess(
        preprocessed=preprocessed,
        predicted_disease=output.disease_name,
        is_uncertain=output.is_uncertain,
    )
    recs = get_recommendations(
        crop_code=crop_code,
        predicted_disease=None if output.crop_mismatch else output.disease_name,
        is_uncertain=output.is_uncertain or output.crop_mismatch,
    )
    payload: dict[str, object] = {
        "crop_code": output.crop_code,
        "detected_crop_code": output.detected_crop_code or output.crop_code,
        "crop_mismatch": output.crop_mismatch,
        "detected_condition_kind": output.detected_condition_kind,
        "disease_name": output.disease_name,
        "top_candidate_class": output.top_candidate_class,
        "confidence_threshold": output.confidence_threshold,
        "is_uncertain": output.is_uncertain,
        "is_calibrated": output.is_calibrated,
        "ranked_probabilities": [
            {
                "class_label": item.class_label,
                "crop_code": item.crop_code,
                "disease_name": item.disease_name,
                "probability": item.probability,
            }
            for item in output.ranked_probabilities
        ],
        "severity": {
            "status": severity.status,
            "level": severity.level,
            "method": severity.method,
            "affected_area_percent": severity.affected_area_percent,
            "note": severity.note,
        },
        "recommendations": {
            "available": recs.available,
            "guidance_level": recs.guidance_level,
            "summary": recs.summary,
            "preventive_practices": list(recs.preventive_practices),
            "crop_management": list(recs.crop_management),
            "monitoring": list(recs.monitoring),
            "expert_consultation": recs.expert_consultation,
            "disclaimer": recs.disclaimer,
        },
        "disclaimer": PRELIMINARY_DISCLAIMER,
    }
    return output, payload


def save_prediction_result(
    session: Session,
    *,
    report: Report,
    output: InferenceOutput,
    result_payload: dict[str, object],
    existing_prediction: Prediction | None = None,
) -> Prediction:
    """Persist completed prediction result transactionally."""
    confidence_decimal = Decimal(f"{output.confidence:.4f}")
    with write_transaction(session):
        if existing_prediction is not None:
            existing_prediction.status = "completed"
            existing_prediction.class_label = output.predicted_class
            existing_prediction.confidence = confidence_decimal
            existing_prediction.result_payload = result_payload
            prediction = existing_prediction
        else:
            prediction = Prediction(
                id=uuid4(),
                report_id=report.id,
                task=report.submission_type,
                model_name=output.model_name,
                model_version=output.model_version,
                status="completed",
                class_label=output.predicted_class,
                confidence=confidence_decimal,
                result_payload=result_payload,
                created_at=datetime.now(UTC),
            )
            session.add(prediction)
        session.flush()
    return prediction


def get_latest_report_prediction(
    session: Session,
    *,
    report_id: UUID,
    user_id: UUID,
) -> Prediction:
    """Return the latest prediction for an owned report or raise PredictionNotFound."""
    report = get_farmer_report(session, report_id=report_id, user_id=user_id)
    prediction = session.scalar(
        select(Prediction)
        .where(Prediction.report_id == report.id)
        .order_by(Prediction.created_at.desc(), Prediction.id.desc())
    )
    if prediction is None:
        raise PredictionNotFound("Prediction not found.")
    return prediction

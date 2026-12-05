"""Authenticated farmer disease prediction endpoints."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from anyio import to_thread
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from krishinetra_api.api.dependencies import require_farmer
from krishinetra_api.api.schemas.farmer import ErrorResponse
from krishinetra_api.api.schemas.prediction import (
    ClassProbabilityItem,
    PredictionResponse,
    RecommendationResponse,
    SeverityAssessmentResponse,
)
from krishinetra_api.core.config import ModelInferenceSettings
from krishinetra_api.db.session import get_db
from krishinetra_api.models.prediction import Prediction
from krishinetra_api.models.user import User
from krishinetra_api.services.crops import CropNotFound, InvalidCropSelection
from krishinetra_api.services.inference import (
    CropDiseaseClassifier,
    IncompatibleModelMetadataError,
    ModelUnavailableError,
    UnsupportedCropForModelError,
    UnsupportedTaskForModelError,
)
from krishinetra_api.services.predictions import (
    PredictionNotFound,
    ReportHasNoImageError,
    execute_inference_pipeline,
    get_latest_report_prediction,
    prepare_prediction_input,
    save_prediction_result,
)
from krishinetra_api.services.preprocessing import ImagePreprocessingError
from krishinetra_api.services.recommendations import PRELIMINARY_DISCLAIMER
from krishinetra_api.services.reports import ReportImageNotFound, ReportNotFound
from krishinetra_api.services.severity import SeverityAssessor
from krishinetra_api.services.storage import ImageStorage, StorageError

router = APIRouter(prefix="/api/v1/reports", tags=["predictions"])

_AUTH_RESPONSES = {
    401: {"model": ErrorResponse, "description": "Missing, invalid, or expired bearer token."},
    403: {"model": ErrorResponse, "description": "Authenticated user does not hold farmer role."},
}


def _to_prediction_response(prediction: Prediction) -> PredictionResponse:
    payload: dict[str, Any] = dict(prediction.result_payload or {})
    severity_data = dict(payload.get("severity") or {})
    rec_data = dict(payload.get("recommendations") or {})
    ranked_data = list(payload.get("ranked_probabilities") or [])

    return PredictionResponse(
        id=prediction.id,
        report_id=prediction.report_id,
        task=prediction.task,  # type: ignore[arg-type]
        model_name=prediction.model_name,
        model_version=prediction.model_version,
        status=prediction.status,  # type: ignore[arg-type]
        predicted_class=prediction.class_label or "uncertain",
        crop_code=str(payload.get("crop_code", "")),
        detected_crop_code=payload.get("detected_crop_code"),
        crop_mismatch=bool(payload.get("crop_mismatch", False)),
        detected_condition_kind=payload.get(
            "detected_condition_kind",
            "uncertain" if bool(payload.get("is_uncertain", False)) else "disease",
        ),
        disease_name=payload.get("disease_name"),
        top_candidate_class=payload.get("top_candidate_class"),
        confidence=float(prediction.confidence or 0.0),
        confidence_threshold=float(payload.get("confidence_threshold", 0.7)),
        is_uncertain=bool(payload.get("is_uncertain", False)),
        is_calibrated=bool(payload.get("is_calibrated", False)),
        ranked_probabilities=[ClassProbabilityItem(**item) for item in ranked_data],
        severity=SeverityAssessmentResponse(
            status=severity_data.get("status", "not_assessed"),
            level=severity_data.get("level", "unknown"),
            method=severity_data.get("method"),
            affected_area_percent=severity_data.get("affected_area_percent"),
            note=str(severity_data.get("note", "Severity was not assessed.")),
        ),
        recommendations=RecommendationResponse(
            available=bool(rec_data.get("available", False)),
            guidance_level=rec_data.get("guidance_level", "general_precautionary"),
            summary=str(rec_data.get("summary", "")),
            preventive_practices=list(rec_data.get("preventive_practices", [])),
            crop_management=list(rec_data.get("crop_management", [])),
            monitoring=list(rec_data.get("monitoring", [])),
            expert_consultation=str(rec_data.get("expert_consultation", "")),
            disclaimer=str(rec_data.get("disclaimer", PRELIMINARY_DISCLAIMER)),
        ),
        disclaimer=str(payload.get("disclaimer", PRELIMINARY_DISCLAIMER)),
        created_at=prediction.created_at,
    )


def _get_storage(request: Request) -> ImageStorage:
    storage = getattr(request.app.state, "image_storage", None)
    if storage is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Image storage unavailable.",
        )
    return storage


def _get_classifier(request: Request) -> CropDiseaseClassifier | None:
    return getattr(request.app.state, "disease_classifier", None)


def _get_model_settings(request: Request) -> ModelInferenceSettings:
    settings = getattr(request.app.state, "model_inference_settings", None)
    return settings if settings is not None else ModelInferenceSettings()


def _get_severity_assessor(request: Request) -> SeverityAssessor | None:
    return getattr(request.app.state, "severity_assessor", None)


@router.post(
    "/{report_id}/predict",
    response_model=PredictionResponse,
    summary="Run AI disease screening for an owned report",
    description=(
        "Preprocess the report's uploaded photograph, execute disease classification off the "
        "event loop, persist the versioned prediction, and return severity and curated guidance."
    ),
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ErrorResponse, "description": "Report or stored image not found."},
        422: {
            "model": ErrorResponse,
            "description": "Report has no image, image is invalid, or crop/task is unsupported.",
        },
        503: {"model": ErrorResponse, "description": "Model or storage unavailable."},
    },
)
async def predict_report_disease(
    report_id: UUID,
    request: Request,
    user: Annotated[User, Depends(require_farmer)],
    session: Annotated[Session, Depends(get_db)],
) -> PredictionResponse:
    storage = _get_storage(request)
    classifier = _get_classifier(request)
    model_settings = _get_model_settings(request)
    severity_assessor = _get_severity_assessor(request)

    try:
        prepared = prepare_prediction_input(
            session,
            storage=storage,
            classifier=classifier,
            report_id=report_id,
            user_id=user.id,
        )
    except (ReportNotFound, ReportImageNotFound) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
    except (
        ReportHasNoImageError,
        CropNotFound,
        InvalidCropSelection,
        UnsupportedCropForModelError,
        UnsupportedTaskForModelError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from None
    except ModelUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from None
    except (StorageError, SQLAlchemyError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Prediction service temporarily unavailable.",
        ) from None

    if (
        prepared.existing_prediction is not None
        and prepared.existing_prediction.status == "completed"
    ):
        return _to_prediction_response(prepared.existing_prediction)

    assert classifier is not None and prepared.image_bytes is not None
    try:
        output, result_payload = await to_thread.run_sync(
            lambda: execute_inference_pipeline(
                classifier=classifier,
                image_bytes=prepared.image_bytes or b"",
                crop_code=prepared.crop.code,
                submission_type=prepared.report.submission_type,
                confidence_threshold=model_settings.confidence_threshold,
                severity_assessor=severity_assessor,
            )
        )
    except ImagePreprocessingError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from None
    except (UnsupportedCropForModelError, UnsupportedTaskForModelError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from None
    except (ModelUnavailableError, IncompatibleModelMetadataError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Disease classification model is unavailable.",
        ) from None

    try:
        prediction = save_prediction_result(
            session,
            report=prepared.report,
            output=output,
            result_payload=result_payload,
            existing_prediction=prepared.existing_prediction,
        )
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to persist prediction result.",
        ) from None

    return _to_prediction_response(prediction)


@router.get(
    "/{report_id}/prediction",
    response_model=PredictionResponse,
    summary="Retrieve latest AI prediction for an owned report",
    description=(
        "Return the most recent persisted prediction for the authenticated farmer's report."
    ),
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ErrorResponse, "description": "Report or prediction not found."},
        503: {"model": ErrorResponse, "description": "Prediction service temporarily unavailable."},
    },
)
def get_report_prediction(
    report_id: UUID,
    user: Annotated[User, Depends(require_farmer)],
    session: Annotated[Session, Depends(get_db)],
) -> PredictionResponse:
    try:
        prediction = get_latest_report_prediction(session, report_id=report_id, user_id=user.id)
    except (ReportNotFound, PredictionNotFound) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Prediction service temporarily unavailable.",
        ) from None
    return _to_prediction_response(prediction)

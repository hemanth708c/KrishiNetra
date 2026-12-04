"""Public read-only crop catalogue and crop-variety endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from krishinetra_api.api.schemas.crop import (
    CropListResponse,
    CropResponse,
    CropVarietyListResponse,
    CropVarietyResponse,
)
from krishinetra_api.api.schemas.farmer import ErrorResponse
from krishinetra_api.db.session import get_db
from krishinetra_api.services.crops import (
    CropNotFound,
    get_active_crop,
    list_active_crop_varieties,
    list_active_crops,
)

router = APIRouter(prefix="/api/v1/crops", tags=["crops"])


@router.get(
    "",
    response_model=CropListResponse,
    summary="List available crops",
    description=(
        "Return active crops ordered predictably, with optional name search and pagination."
    ),
)
def list_crops(
    session: Annotated[Session, Depends(get_db)],
    q: Annotated[
        str | None,
        Query(
            min_length=1,
            max_length=120,
            description="Optional case-insensitive filter on English name, Kannada name, or code.",
        ),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100, description="Maximum items to return.")] = 50,
    offset: Annotated[int, Query(ge=0, description="Number of items to skip.")] = 0,
) -> CropListResponse:
    try:
        crops, total = list_active_crops(session, query=q, limit=limit, offset=offset)
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Crop catalogue temporarily unavailable.",
        ) from None
    return CropListResponse(
        items=[
            CropResponse(id=crop.id, code=crop.code, name_en=crop.name_en, name_kn=crop.name_kn)
            for crop in crops
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{crop_id}",
    response_model=CropResponse,
    summary="Get crop details",
    description="Retrieve an active crop by its database ID.",
    responses={
        404: {"model": ErrorResponse, "description": "Crop not found or unavailable."},
        422: {"model": ErrorResponse, "description": "Invalid request."},
    },
)
def get_crop_detail(
    crop_id: UUID,
    session: Annotated[Session, Depends(get_db)],
) -> CropResponse:
    try:
        crop = get_active_crop(session, crop_id=crop_id)
    except CropNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Crop catalogue temporarily unavailable.",
        ) from None
    return CropResponse(id=crop.id, code=crop.code, name_en=crop.name_en, name_kn=crop.name_kn)


@router.get(
    "/{crop_id}/varieties",
    response_model=CropVarietyListResponse,
    summary="List varieties for a crop",
    description="Return active varieties belonging to an active parent crop.",
    responses={
        404: {"model": ErrorResponse, "description": "Crop not found or unavailable."},
        422: {"model": ErrorResponse, "description": "Invalid request."},
    },
)
def list_crop_varieties(
    crop_id: UUID,
    session: Annotated[Session, Depends(get_db)],
    q: Annotated[
        str | None,
        Query(
            min_length=1,
            max_length=120,
            description="Optional case-insensitive filter on variety name or code.",
        ),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100, description="Maximum items to return.")] = 50,
    offset: Annotated[int, Query(ge=0, description="Number of items to skip.")] = 0,
) -> CropVarietyListResponse:
    try:
        varieties, total = list_active_crop_varieties(
            session, crop_id=crop_id, query=q, limit=limit, offset=offset
        )
    except CropNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Crop catalogue temporarily unavailable.",
        ) from None
    return CropVarietyListResponse(
        crop_id=crop_id,
        items=[
            CropVarietyResponse(
                id=variety.id,
                crop_id=variety.crop_id,
                code=variety.code,
                name_en=variety.name_en,
                name_kn=variety.name_kn,
            )
            for variety in varieties
        ],
        total=total,
        limit=limit,
        offset=offset,
    )

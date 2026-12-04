"""Authenticated farmer profile endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from krishinetra_api.api.dependencies import require_farmer
from krishinetra_api.api.schemas.farmer import (
    ErrorResponse,
    FarmerProfileCreateRequest,
    FarmerProfileResponse,
    FarmerProfileUpdateRequest,
)
from krishinetra_api.db.session import get_db
from krishinetra_api.models.farmer import FarmerProfile
from krishinetra_api.models.user import User
from krishinetra_api.services.farmers import (
    FarmerProfileConflict,
    FarmerProfileNotFound,
    create_farmer_profile,
    get_farmer_profile,
    update_farmer_profile,
)

router = APIRouter(prefix="/api/v1/farmers", tags=["farmers"])

_AUTH_RESPONSES = {
    401: {"model": ErrorResponse, "description": "Missing, invalid, or expired bearer token."},
    403: {"model": ErrorResponse, "description": "Authenticated user does not hold farmer role."},
}


def _to_response(user: User, profile: FarmerProfile) -> FarmerProfileResponse:
    return FarmerProfileResponse(
        id=profile.id,
        user_id=user.id,
        display_name=user.display_name,
        phone_number=user.phone_number,
        phone_verified=user.phone_verified_at is not None,
        preferred_language=user.preferred_language,  # type: ignore[arg-type]
        farm_name=profile.farm_name,
        village=profile.village,
        taluk=profile.taluk,
        district=profile.district,
        state=profile.state,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


@router.get(
    "/me",
    response_model=FarmerProfileResponse,
    summary="Get current farmer profile",
    description="Retrieve the farmer profile belonging to the authenticated farmer.",
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ErrorResponse, "description": "Farmer profile has not been created yet."},
    },
)
def read_my_farmer_profile(
    user: Annotated[User, Depends(require_farmer)],
    session: Annotated[Session, Depends(get_db)],
) -> FarmerProfileResponse:
    try:
        profile = get_farmer_profile(session, user_id=user.id)
    except FarmerProfileNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Farmer profile temporarily unavailable.",
        ) from None
    return _to_response(user, profile)


@router.post(
    "/me",
    response_model=FarmerProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create current farmer profile",
    description="Create a farmer profile associated with the authenticated farmer account.",
    responses={
        **_AUTH_RESPONSES,
        409: {"model": ErrorResponse, "description": "Farmer profile already exists."},
        422: {"model": ErrorResponse, "description": "Invalid request."},
    },
)
def create_my_farmer_profile(
    payload: FarmerProfileCreateRequest,
    user: Annotated[User, Depends(require_farmer)],
    session: Annotated[Session, Depends(get_db)],
) -> FarmerProfileResponse:
    try:
        profile = create_farmer_profile(
            session,
            user=user,
            farm_name=payload.farm_name,
            village=payload.village,
            taluk=payload.taluk,
            district=payload.district,
            state=payload.state,
        )
    except FarmerProfileConflict as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Farmer profile temporarily unavailable.",
        ) from None
    return _to_response(user, profile)


@router.put(
    "/me",
    response_model=FarmerProfileResponse,
    summary="Update current farmer profile",
    description="Update the authenticated farmer's own profile details.",
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ErrorResponse, "description": "Farmer profile has not been created yet."},
        422: {"model": ErrorResponse, "description": "Invalid request."},
    },
)
def update_my_farmer_profile(
    payload: FarmerProfileUpdateRequest,
    user: Annotated[User, Depends(require_farmer)],
    session: Annotated[Session, Depends(get_db)],
) -> FarmerProfileResponse:
    try:
        profile = update_farmer_profile(
            session,
            user=user,
            farm_name=payload.farm_name,
            village=payload.village,
            taluk=payload.taluk,
            district=payload.district,
            state=payload.state,
            display_name=payload.display_name,
            preferred_language=payload.preferred_language,
        )
    except FarmerProfileNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Farmer profile temporarily unavailable.",
        ) from None
    return _to_response(user, profile)

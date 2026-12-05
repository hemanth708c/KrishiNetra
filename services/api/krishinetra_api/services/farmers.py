"""Farmer profile business logic."""

from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from krishinetra_api.db.session import write_transaction
from krishinetra_api.models.farmer import FarmerProfile
from krishinetra_api.models.user import User


class FarmerProfileNotFound(Exception):
    """Raised when the authenticated user has no farmer profile yet."""


class FarmerProfileConflict(Exception):
    """Raised when creating a duplicate farmer profile for a user."""


def get_farmer_profile(session: Session, *, user_id: UUID) -> FarmerProfile:
    """Return the farmer profile owned by user_id or raise FarmerProfileNotFound."""
    profile = session.scalar(select(FarmerProfile).where(FarmerProfile.user_id == user_id))
    if profile is None:
        raise FarmerProfileNotFound("Farmer profile not found.")
    return profile


def create_farmer_profile(
    session: Session,
    *,
    user: User,
    farm_name: str | None,
    village: str | None,
    taluk: str | None,
    district: str | None,
    state: str,
    farm_latitude: float | None = None,
    farm_longitude: float | None = None,
    preferred_language: str | None = None,
) -> FarmerProfile:
    """Create a farmer profile owned strictly by the authenticated user."""
    existing = session.scalar(select(FarmerProfile.id).where(FarmerProfile.user_id == user.id))
    if existing is not None:
        raise FarmerProfileConflict("Farmer profile already exists.")

    profile = FarmerProfile(
        id=uuid4(),
        user_id=user.id,
        farm_name=farm_name,
        village=village,
        taluk=taluk,
        district=district,
        state=state,
        farm_latitude=farm_latitude,
        farm_longitude=farm_longitude,
    )
    try:
        with write_transaction(session):
            if preferred_language is not None:
                user.preferred_language = preferred_language
            session.add(profile)
            session.flush()
    except IntegrityError:
        raise FarmerProfileConflict("Farmer profile already exists.") from None
    return profile


def update_farmer_profile(
    session: Session,
    *,
    user: User,
    farm_name: str | None,
    village: str | None,
    taluk: str | None,
    district: str | None,
    state: str,
    display_name: str | None = None,
    preferred_language: str | None = None,
    farm_latitude: float | None = None,
    farm_longitude: float | None = None,
    update_coordinates: bool = False,
) -> FarmerProfile:
    """Update the authenticated user's own farmer profile transactionally."""
    profile = get_farmer_profile(session, user_id=user.id)
    with write_transaction(session):
        profile.farm_name = farm_name
        profile.village = village
        profile.taluk = taluk
        profile.district = district
        profile.state = state
        if update_coordinates:
            profile.farm_latitude = farm_latitude
            profile.farm_longitude = farm_longitude
        if display_name is not None:
            user.display_name = display_name
        if preferred_language is not None:
            user.preferred_language = preferred_language
        session.flush()
    return profile


def upsert_farmer_location(
    session: Session,
    *,
    user: User,
    latitude: float,
    longitude: float,
) -> FarmerProfile:
    """Save or update verified farm coordinates for the authenticated farmer."""
    profile = session.scalar(select(FarmerProfile).where(FarmerProfile.user_id == user.id))
    with write_transaction(session):
        if profile is None:
            profile = FarmerProfile(
                id=uuid4(),
                user_id=user.id,
                state="Karnataka",
                farm_latitude=latitude,
                farm_longitude=longitude,
            )
            session.add(profile)
        else:
            profile.farm_latitude = latitude
            profile.farm_longitude = longitude
        session.flush()
    return profile

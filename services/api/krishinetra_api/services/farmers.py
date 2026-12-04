"""Farmer profile business logic."""

from collections.abc import Generator
from contextlib import contextmanager
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from krishinetra_api.models.farmer import FarmerProfile
from krishinetra_api.models.user import User


class FarmerProfileNotFound(Exception):
    """Raised when the authenticated user has no farmer profile yet."""


class FarmerProfileConflict(Exception):
    """Raised when creating a duplicate farmer profile for a user."""


@contextmanager
def _write_transaction(session: Session) -> Generator[None, None, None]:
    in_tx = getattr(session, "in_transaction", None)
    if callable(in_tx) and in_tx():
        try:
            yield
            session.commit()
        except Exception:
            session.rollback()
            raise
    else:
        with session.begin():
            yield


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
    )
    try:
        with _write_transaction(session):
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
) -> FarmerProfile:
    """Update the authenticated user's own farmer profile transactionally."""
    profile = get_farmer_profile(session, user_id=user.id)
    with _write_transaction(session):
        profile.farm_name = farm_name
        profile.village = village
        profile.taluk = taluk
        profile.district = district
        profile.state = state
        if display_name is not None:
            user.display_name = display_name
        if preferred_language is not None:
            user.preferred_language = preferred_language
        session.flush()
    return profile

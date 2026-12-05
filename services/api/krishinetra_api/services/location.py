"""Secure farmer location resolution without fabricating coordinates."""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable
from uuid import UUID

from geoalchemy2.elements import WKBElement, WKTElement
from sqlalchemy import select
from sqlalchemy.orm import Session

from krishinetra_api.models.farmer import FarmerProfile
from krishinetra_api.models.report import Report
from krishinetra_api.services.reports import get_farmer_report
from krishinetra_api.services.weather import validate_coordinates

_POINT_RE = re.compile(
    r"^(?:SRID=\d+;)?\s*POINT\s*\(\s*([-+]?\d+(?:\.\d+)?)\s+([-+]?\d+(?:\.\d+)?)\s*\)$",
    re.IGNORECASE,
)


class LocationUnavailableError(LookupError):
    """Raised when no verified coordinates exist for the farmer or report."""


@dataclass(frozen=True)
class ResolvedLocation:
    """Internal coordinate resolution result; coordinates must not be leaked in API responses."""

    latitude: float
    longitude: float
    source: Literal["report_location", "verified_farm_location"]
    district: str | None
    state: str | None


@runtime_checkable
class VerifiedCoordinateResolver(Protocol):
    """Extension hook for a future verified farm-location workflow."""

    def resolve_for_user(
        self, session: Session, *, user_id: UUID
    ) -> tuple[float, float] | None: ...


def extract_point_coordinates(location: object) -> tuple[float, float] | None:
    """Extract (latitude, longitude) from a WKTElement, WKBElement, or WKT string."""
    if location is None:
        return None

    if isinstance(location, WKTElement):
        raw_text = str(location.data)
    elif isinstance(location, str):
        raw_text = location
    elif isinstance(location, WKBElement):
        raw = bytes(location.data)
        return _parse_wkb_point(raw)
    elif isinstance(location, bytes | bytearray):
        return _parse_wkb_point(bytes(location))
    else:
        return None

    match = _POINT_RE.match(raw_text.strip())
    if not match:
        return None
    lon = float(match.group(1))
    lat = float(match.group(2))
    return validate_coordinates(lat, lon)


def _parse_wkb_point(raw: bytes) -> tuple[float, float] | None:
    """Decode little/big-endian WKB or EWKB Point into (latitude, longitude)."""
    if len(raw) < 21:
        return None
    byte_order = raw[0]
    endian = "<" if byte_order == 1 else ">" if byte_order == 0 else None
    if endian is None:
        return None
    geom_type = struct.unpack(f"{endian}I", raw[1:5])[0]
    has_srid = bool(geom_type & 0x20000000)
    base_type = geom_type & 0xFF
    if base_type != 1:
        return None
    offset = 9 if has_srid else 5
    if len(raw) < offset + 16:
        return None
    lon, lat = struct.unpack(f"{endian}dd", raw[offset : offset + 16])
    return validate_coordinates(lat, lon)


def _profile_location_context(
    session: Session, *, user_id: UUID
) -> tuple[str | None, str | None, tuple[float, float] | None]:
    profile = session.scalar(select(FarmerProfile).where(FarmerProfile.user_id == user_id))
    if profile is None:
        return None, None, None
    lat = getattr(profile, "farm_latitude", None)
    lon = getattr(profile, "farm_longitude", None)
    coords = validate_coordinates(lat, lon) if lat is not None and lon is not None else None
    return profile.district, profile.state, coords


def resolve_farmer_weather_location(
    session: Session,
    *,
    user_id: UUID,
    report_id: UUID | None = None,
    verified_resolver: VerifiedCoordinateResolver | None = None,
) -> ResolvedLocation:
    """Resolve verified coordinates for weather queries without inventing coordinates.

    Administrative fields (village, taluk, district) are never converted into guessed
    coordinates. Coordinates are only sourced from an owned report's PostGIS location
    or a future verified farm-location workflow.
    """
    district, state, profile_coords = _profile_location_context(session, user_id=user_id)

    if report_id is not None:
        report = get_farmer_report(session, report_id=report_id, user_id=user_id)
        coords = extract_point_coordinates(report.location)
        if coords is None:
            raise LocationUnavailableError(
                "Selected report does not have verified geographic coordinates. "
                "Administrative area names are not converted into estimated coordinates."
            )
        lat, lon = coords
        return ResolvedLocation(
            latitude=lat,
            longitude=lon,
            source="report_location",
            district=district,
            state=state,
        )

    if verified_resolver is not None:
        verified_coords = verified_resolver.resolve_for_user(session, user_id=user_id)
        if verified_coords is not None:
            lat, lon = validate_coordinates(verified_coords[0], verified_coords[1])
            return ResolvedLocation(
                latitude=lat,
                longitude=lon,
                source="verified_farm_location",
                district=district,
                state=state,
            )

    if profile_coords is not None:
        lat, lon = profile_coords
        return ResolvedLocation(
            latitude=lat,
            longitude=lon,
            source="verified_farm_location",
            district=district,
            state=state,
        )

    latest_report_with_location = session.scalar(
        select(Report)
        .where(Report.submitted_by_user_id == user_id, Report.location.is_not(None))
        .order_by(Report.submitted_at.desc(), Report.created_at.desc(), Report.id.desc())
    )
    if latest_report_with_location is not None:
        coords = extract_point_coordinates(latest_report_with_location.location)
        if coords is not None:
            lat, lon = coords
            return ResolvedLocation(
                latitude=lat,
                longitude=lon,
                source="report_location",
                district=district,
                state=state,
            )

    area_hint = f" ({district}, {state})" if district and state else ""
    raise LocationUnavailableError(
        f"No verified farm or report coordinates are available for weather lookup{area_hint}. "
        "Village or district names are never geocoded into guessed coordinates."
    )

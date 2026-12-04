from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import InstrumentedAttribute

from krishinetra_api.core.config import AuthTokenSettings, RuntimeSecuritySettings
from krishinetra_api.db.session import get_db
from krishinetra_api.main import create_app
from krishinetra_api.models.farmer import FarmerProfile
from krishinetra_api.models.user import RoleAssignment, User
from krishinetra_api.security.rate_limit import InMemoryRateLimiter
from krishinetra_api.security.tokens import create_access_token

_TOKEN_SETTINGS = AuthTokenSettings(signing_secret="f" * 40)


class MemorySession:
    """In-memory session fake for farmer profile unit/API tests."""

    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}
        self.profiles: dict[UUID, FarmerProfile] = {}
        self.pending: list[object] = []
        self._in_tx = False
        self.fail_next_flush_integrity = False
        self.raise_operational_error = False

    def in_transaction(self) -> bool:
        return self._in_tx

    @contextmanager
    def begin(self) -> Generator[None, None, None]:
        self._in_tx = True
        snapshot_profiles = dict(self.profiles)
        try:
            yield
            self.commit()
        except Exception:
            self.profiles = snapshot_profiles
            self.pending.clear()
            self._in_tx = False
            raise

    def add(self, instance: object) -> None:
        self.pending.append(instance)

    def flush(self) -> None:
        if self.fail_next_flush_integrity:
            self.fail_next_flush_integrity = False
            raise IntegrityError("insert", {}, RuntimeError("duplicate"))
        now = datetime.now(UTC)
        for item in self.pending:
            if isinstance(item, FarmerProfile):
                if any(
                    existing.user_id == item.user_id and existing.id != item.id
                    for existing in self.profiles.values()
                ):
                    raise IntegrityError("insert", {}, RuntimeError("duplicate"))
                if item.created_at is None:
                    item.created_at = now
                item.updated_at = now
                self.profiles[item.id] = item
        for profile in self.profiles.values():
            profile.updated_at = now
        self.pending.clear()

    def commit(self) -> None:
        self.pending.clear()
        self._in_tx = False

    def rollback(self) -> None:
        self.pending.clear()
        self._in_tx = False

    def scalar(self, statement: Select[tuple[object]]) -> object | None:
        if self.raise_operational_error:
            raise OperationalError("SELECT 1", {}, RuntimeError("secret-db-host-leak"))
        criterion = statement.whereclause
        entity = statement.column_descriptions[0]["entity"]
        expr = statement.column_descriptions[0]["expr"]

        if entity is User:
            user_id = criterion.right.value
            return self.users.get(user_id)

        if entity is FarmerProfile or (
            isinstance(expr, InstrumentedAttribute) and expr.class_ is FarmerProfile
        ):
            user_id = criterion.right.value
            profile = next(
                (item for item in self.profiles.values() if item.user_id == user_id),
                None,
            )
            if profile is None:
                return None
            if isinstance(expr, InstrumentedAttribute) and expr.key == "id":
                return profile.id
            return profile

        raise AssertionError("unexpected query in farmer profile test")


def _add_user(
    session: MemorySession,
    *,
    roles: tuple[str, ...] = ("farmer",),
    revoked_roles: tuple[str, ...] = (),
    is_active: bool = True,
    display_name: str = "Ramesh Gowda",
    phone_number: str = "+919876543210",
) -> tuple[User, str]:
    user = User(
        id=uuid4(),
        display_name=display_name,
        email="private@example.invalid",
        phone_number=phone_number,
        password_hash="$argon2id$should-never-appear",
        phone_verified_at=None,
        preferred_language="kn",
        is_active=is_active,
    )
    for role in roles:
        assignment = RoleAssignment(id=uuid4(), user_id=user.id, role=role, revoked_at=None)
        assignment.user = user
    for role in revoked_roles:
        assignment = RoleAssignment(
            id=uuid4(),
            user_id=user.id,
            role=role,
            revoked_at=datetime.now(UTC) - timedelta(days=1),
        )
        assignment.user = user
    session.users[user.id] = user
    token = create_access_token(user.id, _TOKEN_SETTINGS)
    return user, token


def _make_client(session: MemorySession) -> TestClient:
    def override_get_db() -> Generator[MemorySession, None, None]:
        yield session

    application = create_app(
        lambda: None,
        session_factory=None,
        auth_token_settings=_TOKEN_SETTINGS,
        rate_limiter=InMemoryRateLimiter(),
        runtime_security_settings=RuntimeSecuritySettings(environment="development"),
    )
    application.dependency_overrides[get_db] = override_get_db
    return TestClient(application)


@pytest.mark.parametrize("method", ["GET", "POST", "PUT"])
def test_farmer_profile_requires_authentication(method: str) -> None:
    client = _make_client(MemorySession())
    payload = {"village": "Mandya", "district": "Mandya"} if method != "GET" else None
    response = client.request(method, "/api/v1/farmers/me", json=payload)
    assert response.status_code == 401


@pytest.mark.parametrize("method", ["GET", "POST", "PUT"])
def test_farmer_profile_rejects_invalid_and_expired_jwt(method: str) -> None:
    session = MemorySession()
    user, _ = _add_user(session)
    client = _make_client(session)
    expired = create_access_token(
        user.id, _TOKEN_SETTINGS, issued_at=datetime.now(UTC) - timedelta(minutes=20)
    )
    payload = {"village": "Mandya"} if method != "GET" else None

    for bad_token in ("not-a-jwt", expired):
        response = client.request(
            method,
            "/api/v1/farmers/me",
            headers={"Authorization": f"Bearer {bad_token}"},
            json=payload,
        )
        assert response.status_code == 401


@pytest.mark.parametrize(
    ("roles", "revoked_roles"),
    [
        (("expert",), ()),
        (("officer",), ()),
        ((), ("farmer",)),
    ],
)
def test_farmer_profile_rejects_non_farmer_or_revoked_farmer_role(
    roles: tuple[str, ...], revoked_roles: tuple[str, ...]
) -> None:
    session = MemorySession()
    _, token = _add_user(session, roles=roles, revoked_roles=revoked_roles)
    client = _make_client(session)
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/v1/farmers/me", headers=headers).status_code == 403
    assert (
        client.post("/api/v1/farmers/me", headers=headers, json={"village": "A"}).status_code == 403
    )
    assert (
        client.put("/api/v1/farmers/me", headers=headers, json={"village": "A"}).status_code == 403
    )


def test_farmer_profile_inactive_user_rejected() -> None:
    session = MemorySession()
    _, token = _add_user(session, is_active=False)
    client = _make_client(session)

    response = client.get("/api/v1/farmers/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_farmer_can_create_retrieve_and_update_own_profile() -> None:
    session = MemorySession()
    user, token = _add_user(session)
    client = _make_client(session)
    headers = {"Authorization": f"Bearer {token}"}

    missing = client.get("/api/v1/farmers/me", headers=headers)
    assert missing.status_code == 404

    created = client.post(
        "/api/v1/farmers/me",
        headers=headers,
        json={
            "farm_name": "  Kaveri Plot ",
            "village": "Srirangapatna",
            "taluk": "Srirangapatna",
            "district": "Mandya",
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["user_id"] == str(user.id)
    assert body["display_name"] == "Ramesh Gowda"
    assert body["phone_number"] == "+919876543210"
    assert body["phone_verified"] is False
    assert body["preferred_language"] == "kn"
    assert body["farm_name"] == "Kaveri Plot"
    assert body["village"] == "Srirangapatna"
    assert body["taluk"] == "Srirangapatna"
    assert body["district"] == "Mandya"
    assert body["state"] == "Karnataka"
    assert "password_hash" not in body
    assert "email" not in body

    fetched = client.get("/api/v1/farmers/me", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == body["id"]

    updated = client.put(
        "/api/v1/farmers/me",
        headers=headers,
        json={
            "farm_name": "Kaveri Organic Farm",
            "village": "Melukote",
            "taluk": "Pandavapura",
            "district": "Mandya",
            "state": "Karnataka",
            "display_name": "  Ramesh H. Gowda ",
            "preferred_language": "en",
        },
    )
    assert updated.status_code == 200
    updated_body = updated.json()
    assert updated_body["id"] == body["id"]
    assert updated_body["user_id"] == str(user.id)
    assert updated_body["farm_name"] == "Kaveri Organic Farm"
    assert updated_body["village"] == "Melukote"
    assert updated_body["taluk"] == "Pandavapura"
    assert updated_body["display_name"] == "Ramesh H. Gowda"
    assert updated_body["preferred_language"] == "en"


def test_duplicate_farmer_profile_creation_returns_409() -> None:
    session = MemorySession()
    _, token = _add_user(session)
    client = _make_client(session)
    headers = {"Authorization": f"Bearer {token}"}

    first = client.post("/api/v1/farmers/me", headers=headers, json={"district": "Hassan"})
    assert first.status_code == 201

    duplicate = client.post("/api/v1/farmers/me", headers=headers, json={"district": "Mysuru"})
    assert duplicate.status_code == 409
    assert len(session.profiles) == 1


def test_concurrent_duplicate_profile_integrity_error_returns_409() -> None:
    session = MemorySession()
    _, token = _add_user(session)
    session.fail_next_flush_integrity = True
    client = _make_client(session)

    response = client.post(
        "/api/v1/farmers/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"district": "Hassan"},
    )
    assert response.status_code == 409


def test_update_missing_farmer_profile_returns_404() -> None:
    session = MemorySession()
    _, token = _add_user(session)
    client = _make_client(session)

    response = client.put(
        "/api/v1/farmers/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"district": "Hassan"},
    )
    assert response.status_code == 404


def test_farmer_cannot_access_or_modify_another_farmers_profile() -> None:
    session = MemorySession()
    farmer_a, token_a = _add_user(session, display_name="Farmer A", phone_number="+919876543211")
    farmer_b, token_b = _add_user(session, display_name="Farmer B", phone_number="+919876543212")
    client = _make_client(session)

    created_a = client.post(
        "/api/v1/farmers/me",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"farm_name": "Farm A", "district": "Kolar"},
    )
    assert created_a.status_code == 201
    profile_a_id = created_a.json()["id"]

    # Farmer B has no profile and cannot see Farmer A's profile.
    assert (
        client.get("/api/v1/farmers/me", headers={"Authorization": f"Bearer {token_b}"}).status_code
        == 404
    )
    assert (
        client.put(
            "/api/v1/farmers/me",
            headers={"Authorization": f"Bearer {token_b}"},
            json={"farm_name": "Hijacked"},
        ).status_code
        == 404
    )

    # Farmer B creates their own profile and only reads their own.
    created_b = client.post(
        "/api/v1/farmers/me",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"farm_name": "Farm B", "district": "Tumakuru"},
    )
    assert created_b.status_code == 201
    assert created_b.json()["user_id"] == str(farmer_b.id)
    assert created_b.json()["id"] != profile_a_id
    assert session.profiles[UUID(profile_a_id)].user_id == farmer_a.id
    assert session.profiles[UUID(profile_a_id)].farm_name == "Farm A"


@pytest.mark.parametrize(
    "payload",
    [
        {"user_id": str(uuid4())},
        {"id": str(uuid4())},
        {"created_at": "2026-01-01T00:00:00Z"},
        {"updated_at": "2026-01-01T00:00:00Z"},
        {"phone_number": "+919999999999"},
        {"farm_name": "   "},
        {"village": ""},
        {"state": "   "},
        {"state": None},
        {"district": "x" * 121},
    ],
)
def test_create_farmer_profile_rejects_protected_and_invalid_fields(
    payload: dict[str, object],
) -> None:
    session = MemorySession()
    _, token = _add_user(session)
    client = _make_client(session)

    response = client.post(
        "/api/v1/farmers/me",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {"user_id": str(uuid4())},
        {"id": str(uuid4())},
        {"display_name": None},
        {"display_name": "   "},
        {"preferred_language": None},
        {"preferred_language": "fr"},
        {"state": None},
        {"village": "   "},
    ],
)
def test_update_farmer_profile_rejects_protected_and_invalid_fields(
    payload: dict[str, object],
) -> None:
    session = MemorySession()
    _, token = _add_user(session)
    client = _make_client(session)
    headers = {"Authorization": f"Bearer {token}"}
    assert (
        client.post("/api/v1/farmers/me", headers=headers, json={"district": "Kolar"}).status_code
        == 201
    )

    response = client.put("/api/v1/farmers/me", headers=headers, json=payload)
    assert response.status_code == 422


def test_database_error_does_not_leak_internal_details() -> None:
    session = MemorySession()
    _, token = _add_user(session)
    client = _make_client(session)
    headers = {"Authorization": f"Bearer {token}"}

    # Make get_current_user pass first, then trigger DB failure during profile read.
    original_scalar = session.scalar

    def fail_on_profile_query(statement: Select[tuple[object]]) -> object | None:
        if statement.column_descriptions[0]["entity"] is FarmerProfile:
            session.raise_operational_error = True
        return original_scalar(statement)

    session.scalar = fail_on_profile_query  # type: ignore[method-assign]
    response = client.get("/api/v1/farmers/me", headers=headers)
    assert response.status_code == 503
    assert "secret-db-host-leak" not in response.text


def test_farmer_endpoints_are_documented_in_openapi() -> None:
    client = _make_client(MemorySession())
    spec = client.get("/openapi.json").json()
    path_item = spec["paths"]["/api/v1/farmers/me"]
    assert set(path_item) >= {"get", "post", "put"}
    assert "401" in path_item["get"]["responses"]
    assert "403" in path_item["get"]["responses"]
    assert "404" in path_item["get"]["responses"]
    assert "409" in path_item["post"]["responses"]
    assert path_item["get"]["security"]

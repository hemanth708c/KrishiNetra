from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Select
from sqlalchemy.exc import IntegrityError

from krishinetra_api.core.config import AuthTokenSettings, RuntimeSecuritySettings
from krishinetra_api.db.session import get_db
from krishinetra_api.main import create_app
from krishinetra_api.models.user import RoleAssignment, User
from krishinetra_api.security.passwords import verify_password
from krishinetra_api.security.rate_limit import InMemoryRateLimiter
from krishinetra_api.security.tokens import decode_access_token

_PHONE = "+14155552671"
_PASSWORD = "a sufficiently strong test-only passphrase"
_TOKEN_SETTINGS = AuthTokenSettings(signing_secret="t" * 40)


class MemorySession:
    """Small unit-test session fake; it does not emulate a SQL database."""

    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}
        self.roles: list[RoleAssignment] = []
        self.pending: list[object] = []
        self.begin_count = 0

    @contextmanager
    def begin(self) -> Generator[None, None, None]:
        self.begin_count += 1
        prior_user_ids = set(self.users)
        prior_role_count = len(self.roles)
        try:
            yield
        except Exception:
            for user_id in set(self.users) - prior_user_ids:
                del self.users[user_id]
            del self.roles[prior_role_count:]
            self.pending.clear()
            raise

    def add(self, instance: object) -> None:
        self.pending.append(instance)

    def flush(self) -> None:
        for item in self.pending:
            if isinstance(item, User):
                if any(user.phone_number == item.phone_number for user in self.users.values()):
                    raise IntegrityError("insert", {}, RuntimeError())
                self.users[item.id] = item
            elif isinstance(item, RoleAssignment):
                self.roles.append(item)
                item.user = self.users[item.user_id]
                item.user.role_assignments.append(item)
        self.pending.clear()

    def scalar(self, statement: Select[tuple[object]]) -> User | None:
        criterion = statement.whereclause
        value = criterion.right.value
        field = criterion.left.key
        if field == "phone_number":
            return next((user for user in self.users.values() if user.phone_number == value), None)
        if field == "id":
            return self.users.get(value)
        raise AssertionError("unexpected query in authentication test")


def make_client(session: MemorySession) -> TestClient:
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


def test_registration_normalizes_phone_hashes_password_and_assigns_only_farmer() -> None:
    session = MemorySession()
    client = make_client(session)

    response = client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "  Hema Rao ",
            "phone_number": "09876543210",
            "password": _PASSWORD,
            "preferred_language": "kn",
        },
    )

    assert response.status_code == 202
    assert response.json() == {"message": "Registration request received."}
    user = next(iter(session.users.values()))
    assert user.phone_number == "+919876543210"
    assert user.display_name == "Hema Rao"
    assert user.password_hash is not None
    assert user.password_hash.startswith("$argon2id$")
    assert verify_password(_PASSWORD, user.password_hash)
    assert user.phone_verified_at is None
    assert [role.role for role in session.roles] == ["farmer"]
    assert session.begin_count == 1


def test_login_accepts_unverified_phone_and_me_loads_database_roles() -> None:
    session = MemorySession()
    client = make_client(session)
    registration = client.post(
        "/api/v1/auth/register",
        json={"display_name": "Farmer", "phone_number": _PHONE, "password": _PASSWORD},
    )
    assert registration.status_code == 202
    user = next(iter(session.users.values()))
    user.phone_verified_at = None

    login = client.post("/api/v1/auth/login", json={"phone_number": _PHONE, "password": _PASSWORD})
    assert login.status_code == 200
    token = login.json()["access_token"]
    assert decode_access_token(token, _TOKEN_SETTINGS) == user.id

    # A role provisioned after token issuance is reflected by the next /me request.
    expert_assignment = RoleAssignment(user_id=user.id, role="expert")
    expert_assignment.user = user

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["roles"] == ["expert", "farmer"]
    assert me.json()["phone_verified"] is False


def test_login_failures_are_generic_and_validation_never_echoes_password(
    caplog,
) -> None:
    client = make_client(MemorySession())
    response = client.post(
        "/api/v1/auth/login", json={"phone_number": _PHONE, "password": "wrong password"}
    )
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid phone number or password."}
    assert "wrong password" not in response.text

    secret_marker = "do-not-echo-this-secret-value"
    with caplog.at_level("DEBUG"):
        invalid = client.post(
            "/api/v1/auth/login",
            json={"phone_number": _PHONE, "password": secret_marker * 100},
        )
    assert invalid.status_code == 422
    assert secret_marker not in invalid.text
    assert secret_marker not in caplog.text


def test_me_requires_bearer_and_registration_is_rate_limited() -> None:
    session = MemorySession()
    client = make_client(session)
    assert client.get("/api/v1/auth/me").status_code == 401

    payload = {"display_name": "Farmer", "phone_number": _PHONE, "password": _PASSWORD}
    responses = [client.post("/api/v1/auth/register", json=payload) for _ in range(6)]
    assert [response.status_code for response in responses].count(429) >= 1
    assert len(session.users) == 1


def test_login_is_rate_limited() -> None:
    client = make_client(MemorySession())
    payload = {"phone_number": _PHONE, "password": _PASSWORD}

    responses = [client.post("/api/v1/auth/login", json=payload) for _ in range(12)]

    assert any(response.status_code == 429 for response in responses)


def test_unknown_and_legacy_passwordless_accounts_use_dummy_hash(monkeypatch) -> None:
    from krishinetra_api.services import auth

    verified_hashes: list[str | None] = []

    def verify(_: str, encoded_hash: str | None) -> bool:
        verified_hashes.append(encoded_hash)
        return False

    monkeypatch.setattr(auth, "verify_password", verify)
    session = MemorySession()

    with pytest.raises(auth.InvalidCredentials):
        auth.authenticate_user(
            session,
            phone_number=_PHONE,
            password=_PASSWORD,
            token_settings=_TOKEN_SETTINGS,
        )

    legacy_user = User(
        display_name="Legacy",
        phone_number=_PHONE,
        password_hash=None,
        is_active=True,
    )
    session.users[legacy_user.id] = legacy_user
    with pytest.raises(auth.InvalidCredentials):
        auth.authenticate_user(
            session,
            phone_number=_PHONE,
            password=_PASSWORD,
            token_settings=_TOKEN_SETTINGS,
        )

    assert len(verified_hashes) == 2
    assert all(
        encoded_hash and encoded_hash.startswith("$argon2id$") for encoded_hash in verified_hashes
    )


def test_new_and_duplicate_registration_responses_match_without_account_mutation() -> None:
    session = MemorySession()
    first_payload = {
        "display_name": "Original Farmer",
        "phone_number": _PHONE,
        "password": _PASSWORD,
    }
    first = make_client(session).post("/api/v1/auth/register", json=first_payload)
    assert first.status_code == 202

    user = next(iter(session.users.values()))
    original_values = (user.display_name, user.password_hash, user.phone_verified_at)
    original_roles = [(assignment.user_id, assignment.role) for assignment in session.roles]
    duplicate = make_client(session).post(
        "/api/v1/auth/register",
        json={
            "display_name": "Different Name",
            "phone_number": _PHONE,
            "password": "a different valid test password",
            "preferred_language": "kn",
        },
    )

    assert duplicate.status_code == first.status_code
    assert duplicate.json() == first.json()
    assert len(session.users) == 1
    assert (user.display_name, user.password_hash, user.phone_verified_at) == original_values
    assert [(assignment.user_id, assignment.role) for assignment in session.roles] == original_roles

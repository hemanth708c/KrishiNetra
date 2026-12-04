from __future__ import annotations

from collections.abc import Generator
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import BinaryExpression, BooleanClauseList, Select
from sqlalchemy.exc import OperationalError
from sqlalchemy.sql.elements import False_, Grouping, True_, UnaryExpression

from krishinetra_api.core.config import AuthTokenSettings, RuntimeSecuritySettings
from krishinetra_api.db.session import get_db
from krishinetra_api.main import create_app
from krishinetra_api.models.crop import Crop, CropVariety
from krishinetra_api.security.rate_limit import InMemoryRateLimiter
from krishinetra_api.services.crops import (
    CropNotFound,
    InvalidCropSelection,
    validate_crop_selection,
)

_TOKEN_SETTINGS = AuthTokenSettings(signing_secret="c" * 40)


def _match_like(text_value: str, pattern: str) -> bool:
    assert pattern.startswith("%") and pattern.endswith("%")
    raw = pattern[1:-1].replace("\\\\", "\\").replace("\\%", "%").replace("\\_", "_")
    return raw.casefold() in text_value.casefold()


def _eval_clause(item: object, clause: object) -> bool:
    if isinstance(clause, Grouping):
        return _eval_clause(item, clause.element)

    if isinstance(clause, BooleanClauseList):
        if clause.operator.__name__ == "or_":
            return any(_eval_clause(item, sub) for sub in clause.clauses)
        return all(_eval_clause(item, sub) for sub in clause.clauses)

    if isinstance(clause, UnaryExpression):
        # e.g. Crop.is_active.is_(True)
        field_name = clause.element.key
        return bool(getattr(item, field_name)) is True

    if isinstance(clause, BinaryExpression):
        field_name = clause.left.key
        value = getattr(item, field_name)
        op_name = clause.operator.__name__
        if isinstance(clause.right, True_):
            right: object = True
        elif isinstance(clause.right, False_):
            right = False
        else:
            right = clause.right.value
        if op_name == "eq":
            return value == right
        if op_name == "is_":
            return value is right
        if op_name in ("ilike", "ilike_op"):
            return isinstance(value, str) and isinstance(right, str) and _match_like(value, right)

    raise AssertionError(f"Unsupported SQLAlchemy clause in fake: {clause!r}")


class CropMemorySession:
    """In-memory session fake evaluating Crop and CropVariety Select queries."""

    def __init__(self) -> None:
        self.crops: list[Crop] = []
        self.varieties: list[CropVariety] = []
        self.raise_operational_error = False

    def _query_rows(self, statement: Select[tuple[object]]) -> list[object]:
        if self.raise_operational_error:
            raise OperationalError("SELECT 1", {}, RuntimeError("secret-crop-db-error"))
        froms = statement.get_final_froms()
        table_name = froms[0].name
        dataset: list[object] = self.crops if table_name == "crops" else self.varieties
        where = statement.whereclause
        rows = [row for row in dataset if where is None or _eval_clause(row, where)]
        if statement._order_by_clauses:
            rows.sort(key=lambda row: (row.name_en, row.code, str(row.id)))
        return rows

    def scalar(self, statement: Select[tuple[object]]) -> object | None:
        rows = self._query_rows(statement)
        expr = statement.column_descriptions[0]["expr"]
        if getattr(expr, "name", None) == "count":
            return len(rows)
        return rows[0] if rows else None

    def scalars(self, statement: Select[tuple[object]]) -> list[object]:
        rows = self._query_rows(statement)
        offset = statement._offset or 0
        limit = statement._limit
        if limit is None:
            return rows[offset:]
        return rows[offset : offset + limit]


def _seed_catalogue(session: CropMemorySession) -> dict[str, UUID]:
    tomato = Crop(id=uuid4(), code="tomato", name_en="Tomato", name_kn="ಟೊಮೆಟೊ", is_active=True)
    maize = Crop(id=uuid4(), code="maize", name_en="Maize", name_kn="ಮೆಕ್ಕೆಜೋಳ", is_active=True)
    ragi = Crop(
        id=uuid4(), code="finger_millet", name_en="Finger Millet", name_kn="ರಾಗಿ", is_active=True
    )
    archived = Crop(
        id=uuid4(), code="old_crop", name_en="Archived Crop", name_kn="ಹಳೆಯ ಬೆಳೆ", is_active=False
    )
    session.crops.extend([tomato, ragi, maize, archived])

    tomato_arka = CropVariety(
        id=uuid4(),
        crop_id=tomato.id,
        code="arka_rakshak",
        name_en="Arka Rakshak",
        name_kn="ಅರ್ಕಾ ರಕ್ಷಕ್",
        is_active=True,
    )
    tomato_sankranthi = CropVariety(
        id=uuid4(),
        crop_id=tomato.id,
        code="sankranthi",
        name_en="Sankranthi",
        name_kn="ಸಂಕ್ರಾಂತಿ",
        is_active=True,
    )
    tomato_retired = CropVariety(
        id=uuid4(),
        crop_id=tomato.id,
        code="retired_var",
        name_en="Retired Tomato",
        name_kn="ನಿವೃತ್ತ",
        is_active=False,
    )
    maize_nah = CropVariety(
        id=uuid4(),
        crop_id=maize.id,
        code="nah_1137",
        name_en="NAH 1137",
        name_kn="ಎನ್‌ಎಎಚ್ 1137",
        is_active=True,
    )
    archived_var = CropVariety(
        id=uuid4(),
        crop_id=archived.id,
        code="old_var",
        name_en="Old Variety",
        name_kn="ಹಳೆಯ ತಳಿ",
        is_active=True,
    )
    session.varieties.extend(
        [tomato_sankranthi, tomato_arka, tomato_retired, maize_nah, archived_var]
    )

    return {
        "tomato": tomato.id,
        "maize": maize.id,
        "ragi": ragi.id,
        "archived": archived.id,
        "tomato_arka": tomato_arka.id,
        "tomato_sankranthi": tomato_sankranthi.id,
        "tomato_retired": tomato_retired.id,
        "maize_nah": maize_nah.id,
    }


def _make_client(session: CropMemorySession) -> TestClient:
    def override_get_db() -> Generator[CropMemorySession, None, None]:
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


def test_list_crops_returns_only_active_crops_in_stable_order() -> None:
    session = CropMemorySession()
    _seed_catalogue(session)
    client = _make_client(session)

    response = client.get("/api/v1/crops")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert [item["code"] for item in body["items"]] == ["finger_millet", "maize", "tomato"]
    assert set(body["items"][0]) == {"id", "code", "name_en", "name_kn"}


def test_list_crops_supports_search_and_pagination() -> None:
    session = CropMemorySession()
    _seed_catalogue(session)
    client = _make_client(session)

    page1 = client.get("/api/v1/crops", params={"limit": 2, "offset": 0})
    assert page1.status_code == 200
    assert page1.json()["total"] == 3
    assert [item["code"] for item in page1.json()["items"]] == ["finger_millet", "maize"]

    page2 = client.get("/api/v1/crops", params={"limit": 2, "offset": 2})
    assert page2.status_code == 200
    assert [item["code"] for item in page2.json()["items"]] == ["tomato"]

    en_search = client.get("/api/v1/crops", params={"q": "tom"})
    assert en_search.status_code == 200
    assert [item["code"] for item in en_search.json()["items"]] == ["tomato"]

    kn_search = client.get("/api/v1/crops", params={"q": "ರಾಗಿ"})
    assert kn_search.status_code == 200
    assert [item["code"] for item in kn_search.json()["items"]] == ["finger_millet"]

    wildcard_search = client.get("/api/v1/crops", params={"q": "%"})
    assert wildcard_search.status_code == 200
    assert wildcard_search.json()["total"] == 0

    assert client.get("/api/v1/crops", params={"limit": 0}).status_code == 422
    assert client.get("/api/v1/crops", params={"limit": 101}).status_code == 422
    assert client.get("/api/v1/crops", params={"offset": -1}).status_code == 422


def test_get_crop_detail_handles_active_inactive_and_unknown() -> None:
    session = CropMemorySession()
    ids = _seed_catalogue(session)
    client = _make_client(session)

    ok = client.get(f"/api/v1/crops/{ids['tomato']}")
    assert ok.status_code == 200
    assert ok.json()["code"] == "tomato"

    assert client.get(f"/api/v1/crops/{ids['archived']}").status_code == 404
    assert client.get(f"/api/v1/crops/{uuid4()}").status_code == 404
    assert client.get("/api/v1/crops/not-a-uuid").status_code == 422


def test_list_crop_varieties_filters_by_active_parent_and_active_varieties() -> None:
    session = CropMemorySession()
    ids = _seed_catalogue(session)
    client = _make_client(session)

    tomato_vars = client.get(f"/api/v1/crops/{ids['tomato']}/varieties")
    assert tomato_vars.status_code == 200
    body = tomato_vars.json()
    assert body["crop_id"] == str(ids["tomato"])
    assert body["total"] == 2
    assert [item["code"] for item in body["items"]] == ["arka_rakshak", "sankranthi"]
    assert all(item["crop_id"] == str(ids["tomato"]) for item in body["items"])

    filtered = client.get(f"/api/v1/crops/{ids['tomato']}/varieties", params={"q": "arka"})
    assert filtered.status_code == 200
    assert [item["code"] for item in filtered.json()["items"]] == ["arka_rakshak"]

    assert client.get(f"/api/v1/crops/{ids['archived']}/varieties").status_code == 404
    assert client.get(f"/api/v1/crops/{uuid4()}/varieties").status_code == 404


def test_validate_crop_selection_accepts_matching_and_rejects_cross_crop_or_inactive() -> None:
    session = CropMemorySession()
    ids = _seed_catalogue(session)

    crop, variety = validate_crop_selection(session, crop_id=ids["tomato"])  # type: ignore[arg-type]
    assert crop.code == "tomato"
    assert variety is None

    crop, variety = validate_crop_selection(
        session,  # type: ignore[arg-type]
        crop_id=ids["tomato"],
        crop_variety_id=ids["tomato_arka"],
    )
    assert crop.code == "tomato"
    assert variety is not None and variety.code == "arka_rakshak"

    with pytest.raises(CropNotFound):
        validate_crop_selection(session, crop_id=ids["archived"])  # type: ignore[arg-type]

    with pytest.raises(CropNotFound):
        validate_crop_selection(session, crop_id=uuid4())  # type: ignore[arg-type]

    with pytest.raises(InvalidCropSelection):
        validate_crop_selection(
            session,  # type: ignore[arg-type]
            crop_id=ids["tomato"],
            crop_variety_id=ids["maize_nah"],
        )

    with pytest.raises(InvalidCropSelection):
        validate_crop_selection(
            session,  # type: ignore[arg-type]
            crop_id=ids["tomato"],
            crop_variety_id=ids["tomato_retired"],
        )

    with pytest.raises(InvalidCropSelection):
        validate_crop_selection(
            session,  # type: ignore[arg-type]
            crop_id=ids["tomato"],
            crop_variety_id=uuid4(),
        )


def test_crop_database_error_does_not_leak_internal_details() -> None:
    session = CropMemorySession()
    session.raise_operational_error = True
    client = _make_client(session)

    response = client.get("/api/v1/crops")
    assert response.status_code == 503
    assert "secret-crop-db-error" not in response.text


def test_crop_endpoints_are_documented_in_openapi() -> None:
    client = _make_client(CropMemorySession())
    spec = client.get("/openapi.json").json()
    assert "/api/v1/crops" in spec["paths"]
    assert "/api/v1/crops/{crop_id}" in spec["paths"]
    assert "/api/v1/crops/{crop_id}/varieties" in spec["paths"]
    assert "404" in spec["paths"]["/api/v1/crops/{crop_id}"]["get"]["responses"]
    assert "404" in spec["paths"]["/api/v1/crops/{crop_id}/varieties"]["get"]["responses"]

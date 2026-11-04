from fastapi.testclient import TestClient

from krishinetra_api.main import create_app


def test_liveness_does_not_require_database() -> None:
    def unavailable_probe() -> None:
        raise AssertionError("liveness must not probe the database")

    response = TestClient(create_app(unavailable_probe)).get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_reports_database_available() -> None:
    response = TestClient(create_app(lambda: None)).get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok"}


def test_readiness_hides_database_failure_details() -> None:
    def failed_probe() -> None:
        raise RuntimeError("sensitive connection details")

    response = TestClient(create_app(failed_probe)).get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "database": "unavailable"}
    assert "sensitive connection details" not in response.text


def test_shutdown_callback_runs_during_lifespan_exit() -> None:
    calls: list[str] = []
    application = create_app(lambda: None, shutdown_callback=lambda: calls.append("disposed"))

    with TestClient(application):
        pass

    assert calls == ["disposed"]

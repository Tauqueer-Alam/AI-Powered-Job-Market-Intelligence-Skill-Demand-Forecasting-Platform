from fastapi.testclient import TestClient
from fastapi import FastAPI
from sqlalchemy import create_engine

from app.core.exceptions import register_exception_handlers
from app.main import app
from app.routers import health as health_router

client = TestClient(app)


def test_health_endpoint_reports_api_status() -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "talenttrend-api"}
    assert response.headers.get("x-request-id")


def test_openapi_docs_are_available() -> None:
    docs_response = client.get("/docs")
    response = client.get("/openapi.json")

    assert docs_response.status_code == 200
    assert "swagger-ui" in docs_response.text
    assert response.status_code == 200
    assert response.json()["info"]["title"] == "TalentTrend AI"
    paths = response.json()["paths"]
    assert "/api/v1/auth/register" in paths
    assert "/api/v1/auth/login" in paths
    assert "/api/v1/auth/refresh" in paths
    assert "/api/v1/auth/logout" in paths
    assert "/api/v1/auth/me/profile" in paths
    assert "/api/v1/jobs" in paths
    assert "/api/v1/jobs/{job_id}" in paths
    assert "/api/v1/jobs/{job_id}/skills" in paths
    assert "/api/v1/analytics/overview" in paths
    assert "/api/v1/analytics/skills" in paths
    assert "/api/v1/analytics/programming-languages" in paths
    assert "/api/v1/analytics/roles" in paths
    assert "/api/v1/analytics/locations" in paths
    assert "/api/v1/analytics/companies" in paths
    assert "/api/v1/analytics/salaries" in paths
    assert "/api/v1/analytics/experience" in paths
    assert "/api/v1/analytics/trends" in paths
    assert "/api/v1/analytics/emerging-skills" in paths
    assert "/api/v1/analytics/skill-roles" in paths
    assert "/api/v1/analytics/skill-combinations" in paths
    assert "/api/v1/skills" in paths
    assert "/api/v1/skills/gap" in paths
    assert "/api/v1/forecasts/skills/{skill_id}" in paths
    assert "/api/v1/forecasts/skills/{skill_id}/train" in paths
    assert "/api/v1/jobs/{job_id}/skills" in paths
    assert "/api/v1/assistant/sessions" in paths
    assert "/api/v1/assistant/sessions/{session_id}/messages" in paths


def test_readiness_checks_database(monkeypatch) -> None:
    test_engine = create_engine("sqlite+pysqlite:///:memory:")
    monkeypatch.setattr(health_router, "engine", test_engine)

    response = client.get("/api/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok"}
    test_engine.dispose()


def test_not_found_error_uses_standard_response() -> None:
    response = client.get("/api/not-a-route")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "http_error"
    assert response.json()["error"]["request_id"]


def test_validation_error_uses_standard_response() -> None:
    validation_app = FastAPI()
    register_exception_handlers(validation_app)

    @validation_app.get("/items")
    def list_items(limit: int = 20) -> dict[str, int]:
        return {"limit": limit}

    response = TestClient(validation_app).get("/items", params={"limit": "invalid"})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert response.json()["error"]["details"]

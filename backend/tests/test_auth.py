from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models import User
from app.core.security import verify_password


@pytest.fixture
def auth_client(monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    monkeypatch.setenv("JWT_SECRET_KEY", "test-signing-key-with-at-least-32-bytes-long")
    get_settings.cache_clear()
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    app.state.test_sessionmaker = test_session

    def override_get_db() -> Generator[Session, None, None]:
        with test_session() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    del app.state.test_sessionmaker
    engine.dispose()
    get_settings.cache_clear()


def register(client: TestClient, email: str = "dev@example.com") -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Dev Person", "email": email, "password": "CorrectHorseBattery9"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_registration_hashes_password_and_sets_refresh_cookie(auth_client: TestClient) -> None:
    response = auth_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Dev Person",
            "email": "Dev@Example.com",
            "password": "CorrectHorseBattery9",
        },
    )

    assert response.status_code == 201
    assert response.json()["user"]["email"] == "dev@example.com"
    assert "password" not in response.json()["user"]
    cookie = response.headers["set-cookie"]
    assert "talenttrend_refresh=" in cookie
    assert "httponly" in cookie.lower()

    with auth_client.app.state.test_sessionmaker() as session:
        user = session.query(User).filter_by(email="dev@example.com").one()
        assert user.password_hash.startswith("$argon2id$")
        assert verify_password("CorrectHorseBattery9", user.password_hash)


def test_duplicate_email_is_case_insensitive(auth_client: TestClient) -> None:
    register(auth_client)

    response = auth_client.post(
        "/api/v1/auth/register",
        json={"full_name": "Other", "email": "DEV@example.com", "password": "CorrectHorseBattery9"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_already_registered"


def test_registration_validates_email_and_password(auth_client: TestClient) -> None:
    invalid_email = auth_client.post(
        "/api/v1/auth/register",
        json={"full_name": "Dev", "email": "not-an-email", "password": "CorrectHorseBattery9"},
    )
    short_password = auth_client.post(
        "/api/v1/auth/register",
        json={"full_name": "Dev", "email": "valid@example.com", "password": "short"},
    )

    assert invalid_email.status_code == 422
    assert short_password.status_code == 422


def test_login_and_current_user_require_valid_access_token(auth_client: TestClient) -> None:
    register(auth_client)
    unauthenticated = auth_client.get("/api/v1/auth/me")
    login_response = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "DEV@example.com", "password": "CorrectHorseBattery9"},
    )
    wrong_password = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "dev@example.com", "password": "wrong-password"},
    )

    assert unauthenticated.status_code == 401
    assert login_response.status_code == 200
    assert wrong_password.status_code == 401
    access_token = login_response.json()["access_token"]
    current = auth_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"})
    invalid = auth_client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid.token.value"})

    assert current.status_code == 200
    assert current.json()["email"] == "dev@example.com"
    assert invalid.status_code == 401


def test_profile_can_be_read_and_updated_with_skills(auth_client: TestClient) -> None:
    auth = register(auth_client)
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    initial = auth_client.get("/api/v1/auth/me/profile", headers=headers)
    updated = auth_client.put(
        "/api/v1/auth/me/profile",
        headers=headers,
        json={
            "education": "BSc Computer Science",
            "experience": "Two years building APIs",
            "location": "Toronto, CA",
            "skills": ["Python", "FastAPI", "Python"],
            "career_interests": ["Backend engineering", "Data platforms"],
        },
    )

    assert initial.status_code == 200
    assert initial.json()["full_name"] == "Dev Person"
    assert updated.status_code == 200, updated.text
    assert updated.json()["skills"] == ["FastAPI", "Python"]
    assert updated.json()["education"] == "BSc Computer Science"
    assert updated.json()["career_interests"] == ["Backend engineering", "Data platforms"]


def test_refresh_rotates_token_and_logout_revokes_refresh(auth_client: TestClient) -> None:
    auth = register(auth_client)
    original_cookie = auth_client.cookies.get("talenttrend_refresh")
    refreshed = auth_client.post("/api/v1/auth/refresh")

    assert refreshed.status_code == 200
    assert refreshed.json()["access_token"] != auth["access_token"]
    next_cookie = auth_client.cookies.get("talenttrend_refresh")
    assert next_cookie != original_cookie

    auth_client.cookies.set("talenttrend_refresh", original_cookie)
    replay = auth_client.post("/api/v1/auth/refresh")
    assert replay.status_code == 401

    auth_client.cookies.set("talenttrend_refresh", next_cookie)
    logout = auth_client.post("/api/v1/auth/logout")
    assert logout.status_code == 204
    assert auth_client.post("/api/v1/auth/refresh").status_code == 401


def test_profile_endpoint_is_protected(auth_client: TestClient) -> None:
    response = auth_client.put("/api/v1/auth/me/profile", json={"location": "Nowhere"})

    assert response.status_code == 401

from collections.abc import Generator
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models import Company, Job, JobSkill, Skill, SkillDemandForecast, User, UserProfile, UserSkill
from app.nlp.taxonomy import SKILL_TAXONOMY


@pytest.fixture
def analysis_client(monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    monkeypatch.setenv("JWT_SECRET_KEY", "stage-seven-test-signing-key-with-32-bytes")
    get_settings.cache_clear()
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db() -> Generator[Session, None, None]:
        with test_session() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.state.analysis_test_sessionmaker = test_session
    with TestClient(app) as client:
        seed_skill_analysis(test_session)
        yield client
    app.dependency_overrides.clear()
    del app.state.analysis_test_sessionmaker
    engine.dispose()
    get_settings.cache_clear()


def seed_skill_analysis(test_session: sessionmaker) -> None:
    with test_session() as session:
        company = Company(name="Actual Data Co", normalized_name="actual data co")
        session.add(company)
        session.flush()
        taxonomy = {definition.canonical_name: definition for definition in SKILL_TAXONOMY}
        skills = {
            name: Skill(
                canonical_name=name,
                slug=taxonomy[name].canonical_slug,
                category=taxonomy[name].category,
                aliases=list(taxonomy[name].aliases),
            )
            for name in ("Python", "FastAPI", "PostgreSQL", "Docker", "Machine Learning")
        }
        session.add_all(skills.values())
        session.flush()

        user_id = uuid4()
        user = User(
            id=user_id,
            email="learner@example.test",
            password_hash=hash_password("correct-horse-battery-7"),
            role="user",
            profile=UserProfile(full_name="Learner"),
        )
        admin = User(
            id=uuid4(),
            email="admin@example.test",
            password_hash=hash_password("correct-horse-battery-8"),
            role="admin",
            profile=UserProfile(full_name="Admin"),
        )
        user.skills.append(UserSkill(skill=skills["Python"]))
        session.add_all([user, admin])
        session.flush()

        jobs = [
            ("Backend Engineer", "Python FastAPI PostgreSQL Docker", ["Python", "FastAPI", "PostgreSQL", "Docker"]),
            ("Backend Engineer", "Python FastAPI PostgreSQL", ["Python", "FastAPI", "PostgreSQL"]),
            ("Backend Engineer", "Python PostgreSQL Machine Learning", ["Python", "PostgreSQL", "Machine Learning"]),
        ]
        for index, (title, description, required) in enumerate(jobs):
            job = Job(
                company_id=company.id,
                source="forecast-test",
                source_job_id=f"forecast-job-{index}",
                dedupe_hash=f"forecast-job-{index}".ljust(64, "0"),
                title=title,
                description=description,
                description_is_snippet=False,
                location="Toronto, CA",
                country_code="CA",
                posted_at=datetime(2026, 12, 1 + index, tzinfo=UTC),
            )
            session.add(job)
            session.flush()
            for name in required:
                session.add(
                    JobSkill(
                        job_id=job.id,
                        skill_id=skills[name].id,
                        confidence=Decimal("1.000"),
                        extraction_method="test_fixture",
                        extractor_version="test-v1",
                    )
                )
        session.commit()


def test_skill_gap_uses_user_profile_and_actual_role_records(analysis_client: TestClient) -> None:
    token = create_access_token(str(uuid4()))
    with analysis_client.app.state.analysis_test_sessionmaker() as session:
        user = session.query(User).filter_by(email="learner@example.test").one()
        token = create_access_token(str(user.id))

    response = analysis_client.post(
        "/api/v1/skills/gap",
        headers={"Authorization": f"Bearer {token}"},
        json={"target_role": "Backend Engineer", "minimum_role_jobs": 3},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ok"
    assert body["role_job_sample_size"] == 3
    assert body["role_skill_sample_size"] == 3
    assert body["matched_skills"] == ["Python"]
    missing = {item["skill"]: item for item in body["missing_skills"]}
    assert set(missing) == {"FastAPI", "PostgreSQL", "Docker", "Machine Learning"}
    assert missing["FastAPI"]["job_count"] == 2
    assert missing["FastAPI"]["priority"] == "high"


def test_skill_gap_accepts_existing_skills_and_refuses_sparse_role_claims(analysis_client: TestClient) -> None:
    with analysis_client.app.state.analysis_test_sessionmaker() as session:
        user = session.query(User).filter_by(email="learner@example.test").one()
        token = create_access_token(str(user.id))

    response = analysis_client.post(
        "/api/v1/skills/gap",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "target_role": "Backend Engineer",
            "existing_skills": ["PYTHON", "Postgres", "FastAPI"],
            "minimum_role_jobs": 10,
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "insufficient_role_data"
    assert response.json()["matched_skills"] == ["FastAPI", "PostgreSQL", "Python"]


def test_role_skill_comparison_and_combinations_use_job_skill_joins(analysis_client: TestClient) -> None:
    roles = analysis_client.get("/api/v1/analytics/skill-roles", params={"role": "Backend"})
    combinations = analysis_client.get(
        "/api/v1/analytics/skill-combinations",
        params={"role": "Backend", "minimum_co_occurrence": 2},
    )

    assert roles.status_code == 200, roles.text
    role = roles.json()["groups"][0]
    assert role["role"] == "Backend Engineer"
    role_skills = {item["skill"]: item["job_count"] for item in role["skills"]}
    assert role_skills["Python"] == 3
    assert role_skills["FastAPI"] == 2

    assert combinations.status_code == 200, combinations.text
    combinations_by_pair = {
        frozenset((item["first_skill"], item["second_skill"])): item["co_occurring_job_count"]
        for item in combinations.json()["combinations"]
    }
    assert combinations_by_pair[frozenset(("Python", "FastAPI"))] == 2
    assert combinations_by_pair[frozenset(("Python", "PostgreSQL"))] == 3


def test_forecast_api_returns_insufficient_history_without_fake_values(analysis_client: TestClient) -> None:
    with analysis_client.app.state.analysis_test_sessionmaker() as session:
        skill = session.query(Skill).filter_by(canonical_name="Python").one()
        skill_id = skill.id

    response = analysis_client.get(f"/api/v1/forecasts/skills/{skill_id}", params={"frequency": "monthly"})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "insufficient_history"
    assert len(body["historical"]) == 1
    assert body["historical"][0]["observed_job_count"] == 3
    assert body["forecast"] == []
    assert body["required_observations"] == 24
    assert body["limitation"]


def test_forecast_training_is_admin_only(analysis_client: TestClient) -> None:
    with analysis_client.app.state.analysis_test_sessionmaker() as session:
        user = session.query(User).filter_by(email="learner@example.test").one()
        token = create_access_token(str(user.id))
        skill_id = session.query(Skill).filter_by(canonical_name="Python").one().id

    response = analysis_client.post(
        f"/api/v1/forecasts/skills/{skill_id}/train",
        headers={"Authorization": f"Bearer {token}"},
        params={"frequency": "monthly", "horizon": 2},
    )

    assert response.status_code == 403


def test_admin_training_with_sparse_history_returns_no_predictions(analysis_client: TestClient) -> None:
    with analysis_client.app.state.analysis_test_sessionmaker() as session:
        admin = session.query(User).filter_by(email="admin@example.test").one()
        token = create_access_token(str(admin.id))
        skill_id = session.query(Skill).filter_by(canonical_name="Python").one().id

    response = analysis_client.post(
        f"/api/v1/forecasts/skills/{skill_id}/train",
        headers={"Authorization": f"Bearer {token}"},
        params={"frequency": "monthly", "horizon": 2},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "insufficient_history"
    assert body["observations"] == 1
    assert body["historical"][0]["observed_job_count"] == 3
    assert body["forecast"] == []
    with analysis_client.app.state.analysis_test_sessionmaker() as session:
        assert session.query(SkillDemandForecast).count() == 0

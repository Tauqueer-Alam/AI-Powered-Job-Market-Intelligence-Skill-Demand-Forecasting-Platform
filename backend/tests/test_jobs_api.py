from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.exceptions import ApplicationError
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models import Job
from app.providers.base import ProviderJob, ProviderSearchPage
from app.services.jobs import search_jobs


@pytest.fixture
def jobs_client(monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    monkeypatch.setenv("ADZUNA_API_ENABLED", "false")
    monkeypatch.setenv("JSEARCH_API_ENABLED", "false")
    monkeypatch.setenv("ADZUNA_COUNTRY", "gb")
    monkeypatch.setenv("DEMO_DATA_ENABLED", "true")
    monkeypatch.setenv("ADZUNA_PERSISTENCE_ALLOWED", "false")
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


def test_demo_search_is_labelled_paginated_and_retrievable(jobs_client: TestClient) -> None:
    response = jobs_client.get("/api/v1/jobs", params={"title": "Data Engineer", "page": 1})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["source"] == "demo"
    assert body["data_mode"] == "demo"
    assert body["persisted"] is True
    assert "DEMO DATA" in body["notice"]
    assert body["total_results"] == 1
    assert "[DEMO]" in body["jobs"][0]["title"]
    assert body["jobs"][0]["demo_data"] is True

    job_id = body["jobs"][0]["id"]
    detail = jobs_client.get(f"/api/v1/jobs/{job_id}")
    assert detail.status_code == 200
    assert detail.json()["source"] == "demo"


def test_demo_search_page_bounds_and_empty_page(jobs_client: TestClient) -> None:
    response = jobs_client.get("/api/v1/jobs", params={"page": 100, "page_size": 2})

    assert response.status_code == 200
    assert response.json()["page"] == 100
    assert response.json()["jobs"] == []
    assert response.json()["total_results"] == 3


def test_adzuna_results_are_not_stored_without_explicit_permission() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    job = ProviderJob(
        source="adzuna",
        source_job_id="adzuna-1",
        title="Research Engineer",
        description="Snippet from provider",
        description_is_snippet=True,
        country_code="gb",
        source_url="https://jobs.example/adzuna-1",
    )

    class StubProvider:
        source_name = "adzuna"

        def search(self, **kwargs) -> ProviderSearchPage:
            return ProviderSearchPage(source="adzuna", page=1, page_size=20, total_results=1, jobs=[job])

    settings = Settings(_env_file=None, adzuna_persistence_allowed=False)
    with Session(engine) as session:
        response = search_jobs(
            session,
            title=None,
            keywords="research",
            location=None,
            country="gb",
            page=1,
            page_size=20,
            settings=settings,
            provider=StubProvider(),
        )
        count = session.scalar(select(func.count()).select_from(Job))

    assert response.data_mode == "live"
    assert response.persisted is False
    assert response.jobs[0].id is None
    assert response.jobs[0].description_is_snippet is True
    assert response.attribution is not None
    assert response.attribution.label == "Adzuna"
    assert response.attribution.minimum_width_px == 116
    assert count == 0
    engine.dispose()


def test_adzuna_results_persist_only_when_allowed() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    job = ProviderJob(
        source="adzuna",
        source_job_id="adzuna-2",
        title="Licensed Research Role",
        country_code="gb",
    )

    class StubProvider:
        source_name = "adzuna"

        def search(self, **kwargs) -> ProviderSearchPage:
            return ProviderSearchPage(source="adzuna", page=1, page_size=20, total_results=1, jobs=[job])

    settings = Settings(_env_file=None, adzuna_persistence_allowed=True)
    with Session(engine) as session:
        response = search_jobs(
            session,
            title=None,
            keywords=None,
            location=None,
            country="gb",
            page=1,
            page_size=20,
            settings=settings,
            provider=StubProvider(),
        )
        count = session.scalar(select(func.count()).select_from(Job))

    assert response.persisted is True
    assert response.jobs[0].id is not None
    assert count == 1
    engine.dispose()


def test_adzuna_permission_does_not_authorize_another_provider() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    job = ProviderJob(source="other-provider", source_job_id="other-1", title="Example", country_code="gb")

    class StubProvider:
        source_name = "other-provider"

        def search(self, **kwargs) -> ProviderSearchPage:
            return ProviderSearchPage(source=self.source_name, page=1, page_size=20, total_results=1, jobs=[job])

    settings = Settings(_env_file=None, adzuna_persistence_allowed=True)
    with Session(engine) as session:
        response = search_jobs(
            session,
            title=None,
            keywords=None,
            location=None,
            country="gb",
            page=1,
            page_size=20,
            settings=settings,
            provider=StubProvider(),
        )
        count = session.scalar(select(func.count()).select_from(Job))

    assert response.persisted is False
    assert response.jobs[0].id is None
    assert count == 0
    engine.dispose()


def test_legacy_adzuna_app_id_environment_name_is_supported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADZUNA_APPID", "test-app-id")
    settings = Settings(_env_file=None)

    assert settings.adzuna_app_id == "test-app-id"


def test_enabled_live_mode_does_not_silently_use_demo_without_credentials() -> None:
    settings = Settings(
        _env_file=None,
        adzuna_api_enabled=True,
        demo_data_enabled=True,
        adzuna_app_id=None,
        adzuna_api_key=None,
    )

    with pytest.raises(ApplicationError) as error:
        from app.services.jobs import get_job_provider

        get_job_provider(settings)

    assert error.value.status_code == 503
    assert error.value.code == "adzuna_credentials_missing"


def test_live_search_route_uses_mock_provider_and_returns_attribution(
    jobs_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.routers.v1 import jobs as jobs_router

    job = ProviderJob(
        source="adzuna",
        source_job_id="adzuna-api-test",
        title="Research Engineer",
        description="Provider excerpt only",
        description_is_snippet=True,
        country_code="gb",
        source_url="https://jobs.example/adzuna-api-test",
    )

    class StubProvider:
        source_name = "adzuna"

        def search(self, **kwargs) -> ProviderSearchPage:
            return ProviderSearchPage(
                source="adzuna",
                page=kwargs["page"],
                page_size=kwargs["page_size"],
                total_results=2,
                jobs=[job, job],
            )

    monkeypatch.setattr(jobs_router, "get_job_provider", lambda settings: StubProvider())
    response = jobs_client.get("/api/v1/jobs", params={"title": "Research", "page": 2})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["data_mode"] == "live"
    assert body["persisted"] is False
    assert body["total_results"] == 2
    assert len(body["jobs"]) == 1
    assert body["jobs"][0]["id"] is None
    assert body["jobs"][0]["description_is_snippet"] is True
    assert body["attribution"]["label"] == "Adzuna"
    assert body["attribution"]["minimum_width_px"] == 116


def test_job_skills_endpoint_lazily_extracts_stored_description(jobs_client: TestClient) -> None:
    from app.providers.base import ProviderJob
    from app.repositories.jobs import upsert_provider_jobs

    with jobs_client.app.state.test_sessionmaker() as session:
        job = upsert_provider_jobs(
            session,
            [
                ProviderJob(
                    source="skill-api-test",
                    source_job_id="skills-001",
                    title="Python Developer",
                    description="Build with Python, FastAPI and PostgreSQL.",
                    country_code="gb",
                )
            ],
        )[0]
        job_id = job.id

    response = jobs_client.get(f"/api/v1/jobs/{job_id}/skills")

    assert response.status_code == 200, response.text
    assert {skill["canonical_name"] for skill in response.json()} == {
        "Python",
        "FastAPI",
        "PostgreSQL",
    }
    assert {skill["category"] for skill in response.json()} == {
        "Programming Languages",
        "Backend Development",
        "Databases",
    }
    assert all(skill["extractor_version"] == "spacy-phrase-rules-v1" for skill in response.json())

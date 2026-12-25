from datetime import UTC, datetime

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.models import Company, Job
from app.providers.base import ProviderJob
from app.repositories.jobs import upsert_provider_jobs


def test_provider_job_upsert_prevents_duplicates_and_tracks_seen_time() -> None:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    job = ProviderJob(
        source="provider-test",
        source_job_id="external-001",
        title="Data Engineer",
        description="Short snippet",
        description_is_snippet=True,
        company_name="Example Company",
        country_code="gb",
        source_url="https://provider.test/jobs/1",
        posted_at=datetime(2026, 11, 1, tzinfo=UTC),
    )

    with Session(engine) as session:
        first = upsert_provider_jobs(session, [job])[0]
        first_seen = first.first_seen_at
        second = upsert_provider_jobs(
            session,
            [job.model_copy(update={"title": "Updated Data Engineer"})],
        )[0]
        count = session.scalar(select(func.count()).select_from(Job))
        company_count = session.scalar(select(func.count()).select_from(Company))

        assert first.id == second.id
        assert second.title == "Updated Data Engineer"
        assert second.first_seen_at == first_seen
        assert second.last_seen_at is not None
        assert second.description_is_snippet is True
        assert second.source_url == "https://provider.test/jobs/1"
        assert count == 1
        assert company_count == 1

    engine.dispose()

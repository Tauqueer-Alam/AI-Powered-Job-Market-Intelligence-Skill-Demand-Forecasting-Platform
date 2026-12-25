from datetime import UTC, datetime

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.models import JobSkill, Skill
from app.nlp.extractor import EXTRACTOR_VERSION, get_skill_extractor
from app.providers.base import ProviderJob
from app.repositories.jobs import upsert_provider_jobs
from app.services.skills import extract_and_persist_job_skills, get_job_skills


def make_job(description: str, *, snippet: bool = False) -> ProviderJob:
    return ProviderJob(
        source="skill-test",
        source_job_id="job-001",
        title="Backend Engineer",
        description=description,
        description_is_snippet=snippet,
        country_code="gb",
        posted_at=datetime(2026, 12, 1, tzinfo=UTC),
    )


def test_extraction_persists_skills_and_reprocessing_replaces_stale_links() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool)
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        job = upsert_provider_jobs(
            session,
            [make_job("Build services in Python with PostgreSQL and Docker.")],
        )[0]
        links = extract_and_persist_job_skills(session, job.id)
        assert {link.skill.canonical_name for link in links} == {"Python", "PostgreSQL", "Docker"}
        assert all(link.extractor_version == EXTRACTOR_VERSION for link in links)
        assert all(link.extraction_method == "spacy_phrase_matcher" for link in links)

        extractor = get_skill_extractor()
        updated = extractor.extract("Build services in Python only.")
        from app.services.skills import persist_extracted_skills

        persist_extracted_skills(session, job.id, updated, extractor_version="rules-v2")
        session.commit()
        refreshed = get_job_skills(session, job.id)
        assert [link.skill.canonical_name for link in refreshed] == ["Python"]
        assert refreshed[0].extractor_version == "rules-v2"
        assert session.scalar(select(func.count()).select_from(JobSkill)) == 1
        assert session.scalar(select(func.count()).select_from(Skill)) == 3

    engine.dispose()


def test_snippet_descriptions_are_not_treated_as_complete_skill_evidence() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool)
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        job = upsert_provider_jobs(
            session,
            [make_job("Python with PostgreSQL", snippet=True)],
        )[0]
        result = extract_and_persist_job_skills(session, job.id)

        assert result == []
        assert session.scalar(select(func.count()).select_from(Skill)) == 0
        assert session.scalar(select(func.count()).select_from(JobSkill)) == 0

    engine.dispose()

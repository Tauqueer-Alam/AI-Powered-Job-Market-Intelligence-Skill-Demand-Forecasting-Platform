from datetime import UTC, datetime
import re
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import ApplicationError
from app.models import Job, JobSkill, Skill
from app.nlp.extractor import EXTRACTOR_VERSION, EXTRACTION_METHOD, ExtractedSkill, get_skill_extractor
from app.nlp.taxonomy import SKILL_TAXONOMY, resolve_skill


def _insert(table, dialect: str):
    if dialect == "postgresql":
        return pg_insert(table)
    if dialect == "sqlite":
        return sqlite_insert(table)
    raise RuntimeError(f"Skill upsert is not configured for dialect: {dialect}")


def ensure_skill(session: Session, name: str, slug: str) -> UUID:
    definition = resolve_skill(name)
    if definition:
        name, slug = definition.canonical_name, definition.canonical_slug
    values = dict(
        canonical_name=name, slug=slug,
        category=definition.category if definition else None,
        aliases=list(definition.aliases) if definition else [],
    )
    existing = session.scalar(select(Skill).where(func.lower(Skill.canonical_name) == name.lower()))
    if existing is None:
        inserted = session.scalar(
            _insert(Skill, session.get_bind().dialect.name).values(**values)
            .on_conflict_do_nothing().returning(Skill.id)
        )
        if inserted:
            return inserted
        existing = session.scalar(select(Skill).where(Skill.slug == slug))
        if existing is None or existing.canonical_name.casefold() != name.casefold():
            raise ApplicationError(422, "invalid_skill", "This skill conflicts with another skill name")
    if definition:
        existing.canonical_name = name
        existing.category = definition.category
        existing.aliases = values["aliases"]
    return existing.id


def persist_extracted_skills(
    session: Session,
    job_id: UUID,
    extracted: list[ExtractedSkill],
    *,
    extractor_version: str = EXTRACTOR_VERSION,
    extraction_method: str = EXTRACTION_METHOD,
) -> list[JobSkill]:
    dialect = session.get_bind().dialect.name
    now = datetime.now(UTC)
    skill_ids: dict[str, UUID] = {}
    for result in extracted:
        definition = next(
            (item for item in SKILL_TAXONOMY if item.canonical_name == result.canonical_name),
            None,
        )
        if definition is None:
            raise ValueError(f"Skill is missing from taxonomy: {result.canonical_name}")
        skill_ids[result.canonical_name] = ensure_skill(
            session, definition.canonical_name, definition.canonical_slug
        )
    session.flush()
    session.execute(
        JobSkill.__table__.delete().where(JobSkill.job_id == job_id)
    )
    for result in extracted:
        statement = _insert(JobSkill, dialect).values(
            job_id=job_id,
            skill_id=skill_ids[result.canonical_name],
            confidence=result.confidence,
            extraction_method=extraction_method,
            extractor_version=extractor_version,
            extracted_at=now,
        )
        statement = statement.on_conflict_do_update(
            index_elements=["job_id", "skill_id"],
            set_={
                "confidence": statement.excluded.confidence,
                "extraction_method": statement.excluded.extraction_method,
                "extractor_version": statement.excluded.extractor_version,
                "extracted_at": statement.excluded.extracted_at,
            },
        )
        session.execute(statement)

    session.flush()
    return list(
        session.scalars(
            select(JobSkill)
            .options(selectinload(JobSkill.skill))
            .where(JobSkill.job_id == job_id)
            .order_by(JobSkill.skill_id)
        )
    )


def extract_job_evidence(job: Job) -> list[ExtractedSkill]:
    if job.source == "greenhouse" and job.description:
        # Employer boilerplate (especially AI hiring notices) is not a qualification.
        body = job.description
        start = re.search(
            r"\b(what you[’']ll (?:do|be doing)|responsibilities|what we.re looking for|"
            r"the opportunity|main duties|job description|the impact you will have|your expertise|"
            r"about the job|minimum (?:requirements|qualifications)|who you are|a typical day)\b",
            body, re.I,
        )
        if start:
            body = body[start.start():]
        body = re.split(
            r"\b(equal opportunity employer|pay transparency notice|about mongodb|about databricks|"
            r"inclusion @ rubrik|our commitment to (?:diversity|inclusion)|recruiting scams|"
            r"what you can look forward to|benefits and perks|our use of ai|ai in hiring)\b",
            body, maxsplit=1, flags=re.I,
        )[0]
        return get_skill_extractor().extract(job.title + ". " + body)
    if job.source == "youth4work" and (job.source_metadata or {}).get("listed_skills"):
        return get_skill_extractor().extract(job.title + ". " + job.source_metadata["listed_skills"])
    # Never interpret a provider excerpt as a complete specification.
    text = job.title if job.description_is_snippet or not job.description else job.description
    return get_skill_extractor().extract(text)


def extract_and_persist_job_skills(
    session: Session,
    job_id: UUID,
    *,
    extractor_version: str = EXTRACTOR_VERSION,
    commit: bool = True,
) -> list[JobSkill]:
    job = session.scalar(select(Job).where(Job.id == job_id))
    if job is None:
        raise ApplicationError(404, "job_not_found", "Job was not found")
    results = extract_job_evidence(job)
    partial = job.description_is_snippet or not job.description
    explicit = job.source == "youth4work" and (job.source_metadata or {}).get("listed_skills")
    stored = persist_extracted_skills(
        session,
        job.id,
        results,
        extractor_version="title-v1" if partial and not explicit else extractor_version,
        extraction_method="listed_skills_and_title" if explicit else "title_only" if partial else EXTRACTION_METHOD,
    )
    if commit:
        session.commit()
    return stored


def get_job_skills(session: Session, job_id: UUID) -> list[JobSkill]:
    exists = session.scalar(select(Job.id).where(Job.id == job_id))
    if exists is None:
        raise ApplicationError(404, "job_not_found", "Job was not found")
    return list(
        session.scalars(
            select(JobSkill)
            .options(selectinload(JobSkill.skill))
            .where(JobSkill.job_id == job_id)
            .order_by(JobSkill.skill_id)
        )
    )

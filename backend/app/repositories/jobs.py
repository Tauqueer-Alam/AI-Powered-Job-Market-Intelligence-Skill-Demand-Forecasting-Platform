from hashlib import sha256
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session, selectinload

from app.models import Company, Job
from app.providers.base import ProviderJob


def _insert(table, dialect: str):
    if dialect == "postgresql":
        return pg_insert(table)
    if dialect == "sqlite":
        return sqlite_insert(table)
    raise RuntimeError(f"Job upsert is not configured for dialect: {dialect}")


def _normalized_company_name(value: str) -> str:
    return " ".join(value.casefold().split())


def upsert_provider_jobs(session: Session, jobs: list[ProviderJob], *, commit: bool = True) -> list[Job]:
    dialect = session.get_bind().dialect.name
    now = datetime.now(UTC)
    company_ids: dict[str, UUID] = {}
    job_ids: list[UUID] = []

    for item in jobs:
        company_id = None
        if item.company_name and item.company_name.strip():
            company_name = item.company_name.strip()
            normalized_name = _normalized_company_name(company_name)
            if normalized_name not in company_ids:
                company_insert = _insert(Company, dialect).values(
                    name=company_name,
                    normalized_name=normalized_name,
                )
                session.execute(
                    company_insert.on_conflict_do_nothing(index_elements=["normalized_name"])
                )
                company = session.scalar(
                    select(Company).where(Company.normalized_name == normalized_name)
                )
                if company is None:
                    raise RuntimeError("Company upsert did not return a company")
                company_ids[normalized_name] = company.id
            company_id = company_ids[normalized_name]

        dedupe_hash = sha256(f"{item.source}:{item.source_job_id}".encode("utf-8")).hexdigest()
        values = {
            "company_id": company_id,
            "source": item.source,
            "source_job_id": item.source_job_id,
            "dedupe_hash": dedupe_hash,
            "title": item.title,
            "description": item.description,
            "description_is_snippet": item.description_is_snippet,
            "source_url": item.source_url,
            "location": item.location,
            "country_code": item.country_code.upper(),
            "employment_type": item.employment_type,
            "salary_min": item.salary_min,
            "salary_max": item.salary_max,
            "salary_currency": item.salary_currency,
            "salary_period": item.salary_period,
            "salary_is_predicted": item.salary_is_predicted,
            "posted_at": item.posted_at,
            "last_seen_at": now,
            "source_metadata": item.metadata,
        }
        statement = _insert(Job, dialect).values(**values)
        update_fields = {
            key: getattr(statement.excluded, key)
            for key in values
            if key not in {"source", "source_job_id", "dedupe_hash"}
        }
        update_fields["updated_at"] = now
        statement = statement.on_conflict_do_update(
            index_elements=["source", "source_job_id"],
            set_=update_fields,
        ).returning(Job.id)
        job_ids.append(session.execute(statement).scalar_one())

    if commit:
        session.commit()
    stored_jobs = list(
        session.scalars(
            select(Job)
            .execution_options(populate_existing=True)
            .options(selectinload(Job.company))
            .where(Job.id.in_(job_ids))
        )
    ) if job_ids else []
    by_id = {job.id: job for job in stored_jobs}
    return [by_id[job_id] for job_id in job_ids]


def get_job(session: Session, job_id: UUID) -> Job | None:
    return session.scalar(
        select(Job).options(selectinload(Job.company)).where(Job.id == job_id)
    )


def count_by_source(session: Session, source: str) -> int:
    return int(session.scalar(select(func.count()).select_from(Job).where(Job.source == source)) or 0)

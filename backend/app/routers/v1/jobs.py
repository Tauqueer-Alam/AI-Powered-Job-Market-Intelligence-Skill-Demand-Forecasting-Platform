import logging
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from fastapi.security import HTTPAuthorizationCredentials

from app.core.config import get_settings
from app.core.exceptions import ApplicationError
from app.providers.limits import reserve_daily
from app.database.session import get_db
from app.providers.base import JobProvider
from app.routers.deps import bearer_scheme, get_current_user
from app.schemas.common import JobRead, JobSearchResponse, JobSkillRead
from app.services.markets import canonical_city
from app.services.jobs import get_job, get_job_provider, search_jobs
from app.services.skills import extract_and_persist_job_skills, get_job_skills

logger = logging.getLogger(__name__)
router = APIRouter(tags=["jobs"])


@router.get("", response_model=JobSearchResponse)
def search_job_listings(
    title: str | None = Query(default=None, max_length=200),
    keywords: str | None = Query(default=None, max_length=300),
    location: str | None = Query(default=None, max_length=160),
    country: str | None = Query(default=None, min_length=2, max_length=2, pattern="^[A-Za-z]{2}$"),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    page: int = Query(default=1, ge=1, le=100),
    page_size: int = Query(default=20, ge=1, le=50),
    session: Session = Depends(get_db),
) -> JobSearchResponse:
    settings = get_settings()
    if settings.jsearch_api_enabled or settings.adzuna_api_enabled:
        user = get_current_user(credentials, session)
    provider: JobProvider = get_job_provider(settings)
    if settings.jsearch_api_enabled and settings.environment == "production":
        if not any(value and value.strip() for value in (title, keywords, location)):
            raise ApplicationError(422, "search_required", "Enter a job title or location for a live search.")
        if page != 1:
            raise ApplicationError(422, "single_page", "Narrow your search to see other live results.")
        if not reserve_daily(session, f"jsearch:{user.id}", 2) or not reserve_daily(
            session, "jsearch", settings.jsearch_daily_budget
        ):
            session.rollback()
            raise ApplicationError(429, "daily_search_limit", "Today's live search limit has been reached. Search stored jobs or try again tomorrow.")
        session.commit()
    results = search_jobs(
        session,
        title=title,
        keywords=keywords,
        location=canonical_city(location) if (country or settings.adzuna_country).lower() == "in" else location,
        country=(country or settings.adzuna_country).lower(),
        page=page,
        page_size=page_size,
        settings=settings,
        provider=provider,
    )
    logger.info(
        "Job search completed provider=%s page=%s returned=%s total=%s persisted=%s",
        results.source,
        results.page,
        len(results.jobs),
        results.total_results,
        results.persisted,
    )
    return results


@router.get("/{job_id}", response_model=JobRead)
def read_job(job_id: UUID, session: Session = Depends(get_db)) -> JobRead:
    return get_job(session, job_id)


@router.get("/{job_id}/skills", response_model=list[JobSkillRead])
def read_job_skills(job_id: UUID, session: Session = Depends(get_db)) -> list[JobSkillRead]:
    links = get_job_skills(session, job_id)
    if not links and not get_job(session, job_id).description_is_snippet:
        links = extract_and_persist_job_skills(session, job_id)
    return [
        JobSkillRead(
            canonical_name=link.skill.canonical_name,
            category=link.skill.category or "Uncategorized",
            confidence=float(link.confidence),
            extraction_method=link.extraction_method,
            extractor_version=link.extractor_version,
        )
        for link in links
    ]

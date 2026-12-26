from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import ApplicationError
from app.models import Job
from app.providers.adzuna import AdzunaClient
from app.providers.jsearch import JSearchClient
from app.providers.base import JobProvider, ProviderJob, ProviderSearchPage
from app.providers.demo import DemoJobProvider
from app.repositories.jobs import get_job as get_stored_job
from app.repositories.jobs import upsert_provider_jobs
from app.schemas.common import JobAttribution, JobRead, JobSearchResponse
from app.services.skills import extract_and_persist_job_skills


ADZUNA_DOMAINS = {
    "gb": "https://www.adzuna.co.uk/",
    "us": "https://www.adzuna.com/",
    "au": "https://www.adzuna.com.au/",
    "ca": "https://www.adzuna.ca/",
    "in": "https://www.adzuna.in/",
    "fr": "https://www.adzuna.fr/",
    "de": "https://www.adzuna.de/",
    "nl": "https://www.adzuna.nl/",
    "za": "https://www.adzuna.co.za/",
}


def get_job_provider(settings: Settings | None = None) -> JobProvider:
    settings = settings or get_settings()
    if settings.jsearch_api_enabled:
        if not settings.jsearch_api_key:
            raise ApplicationError(503, "jsearch_credentials_missing", "JSearch API mode is enabled but credentials are not configured")
        return JSearchClient(
            api_key=settings.jsearch_api_key,
            api_host=settings.jsearch_api_host,
            requests_per_minute=settings.jsearch_requests_per_minute,
            timeout_seconds=settings.jsearch_timeout_seconds,
        )
    if settings.adzuna_api_enabled:
        if not settings.adzuna_app_id or not settings.adzuna_api_key:
            raise ApplicationError(
                503,
                "adzuna_credentials_missing",
                "Adzuna API mode is enabled but credentials are not configured",
            )
        return AdzunaClient(
            app_id=settings.adzuna_app_id,
            api_key=settings.adzuna_api_key,
            requests_per_minute=settings.adzuna_requests_per_minute,
            timeout_seconds=settings.adzuna_timeout_seconds,
        )
    if settings.demo_data_enabled:
        return DemoJobProvider()
    raise ApplicationError(
        503,
        "job_provider_unavailable",
        "Provider search is offline. Browse stored jobs or configure a provider with current credentials.",
    )


def _orm_to_read(job: Job) -> JobRead:
    from app.services.lifecycle import status
    metadata = job.source_metadata or {}
    return JobRead(
        id=job.id,
        company_id=job.company_id,
        source=job.source,
        source_job_id=job.source_job_id or "",
        title=job.title,
        description=job.description,
        description_is_snippet=job.description_is_snippet,
        source_url=job.source_url,
        company_name=job.company.name if job.company else None,
        location=job.location,
        country_code=job.country_code,
        employment_type=job.employment_type,
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        salary_currency=job.salary_currency,
        salary_period=job.salary_period,
        salary_is_predicted=job.salary_is_predicted,
        posted_at=job.posted_at,
        first_seen_at=job.first_seen_at,
        last_seen_at=job.last_seen_at,
        availability=status(job), work_mode=job.work_mode,
        demo_data=job.source == "demo" or bool(metadata.get("demo")),
    )


def _provider_to_read(job: ProviderJob) -> JobRead:
    return JobRead(
        source=job.source,
        source_job_id=job.source_job_id,
        title=job.title,
        description=job.description,
        description_is_snippet=job.description_is_snippet,
        source_url=job.source_url,
        company_name=job.company_name,
        location=job.location,
        country_code=job.country_code,
        employment_type=job.employment_type,
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        salary_currency=job.salary_currency,
        salary_period=job.salary_period,
        salary_is_predicted=job.salary_is_predicted,
        posted_at=job.posted_at,
        demo_data=job.source == "demo" or bool(job.metadata.get("demo")),
    )


def _search(provider: JobProvider, **kwargs) -> ProviderSearchPage:
    if isinstance(provider, (AdzunaClient, JSearchClient)):
        with provider:
            return provider.search(**kwargs)
    return provider.search(**kwargs)


def search_jobs(
    session: Session,
    *,
    title: str | None,
    keywords: str | None,
    location: str | None,
    country: str,
    page: int,
    page_size: int,
    settings: Settings | None = None,
    provider: JobProvider | None = None,
) -> JobSearchResponse:
    settings = settings or get_settings()
    provider = provider or get_job_provider(settings)
    result = _search(
        provider,
        country=country,
        title=title,
        keywords=keywords,
        location=location,
        page=page,
        page_size=page_size,
    )
    unique_jobs: list[ProviderJob] = []
    seen_identities: set[tuple[str, str]] = set()
    for job in result.jobs:
        identity = (job.source, job.source_job_id)
        if identity not in seen_identities:
            unique_jobs.append(job)
            seen_identities.add(identity)

    may_persist = provider.source_name == "demo" or (
        provider.source_name == "adzuna" and settings.adzuna_persistence_allowed
    ) or (
        provider.source_name == "jsearch" and settings.jsearch_persistence_allowed
    )
    stored_jobs = upsert_provider_jobs(session, unique_jobs, commit=False) if may_persist else []
    if may_persist:
        for job in stored_jobs:
            extract_and_persist_job_skills(session, job.id, commit=False)
        session.commit()
        jobs = [_orm_to_read(job) for job in stored_jobs]
    else:
        jobs = [_provider_to_read(job) for job in unique_jobs]

    attribution = None
    notice = None
    if provider.source_name == "jsearch":
        attribution = JobAttribution(label="JSearch", href="https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch", minimum_width_px=116, minimum_height_px=23)
        notice = "JSearch may return provider listings; display the required provider attribution and follow account licence and quota rules."
    elif provider.source_name == "adzuna":
        attribution = JobAttribution(
            label="Adzuna",
            href=ADZUNA_DOMAINS.get(country.lower(), "https://www.adzuna.com/"),
            minimum_width_px=116,
            minimum_height_px=23,
        )
        notice = (
            "Adzuna may return description snippets rather than full descriptions. "
            "Display the required Adzuna attribution and follow your account's licence and quota."
        )
    elif provider.source_name == "demo":
        notice = "DEMO DATA: fictional examples only; not real vacancies or market statistics."

    return JobSearchResponse(
        source=result.source,
        data_mode="demo" if provider.source_name == "demo" else "live",
        total_results=result.total_results,
        page=result.page,
        page_size=result.page_size,
        persisted=may_persist,
        jobs=jobs,
        attribution=attribution,
        notice=notice,
    )


def get_job(session: Session, job_id: UUID) -> JobRead:
    job = get_stored_job(session, job_id)
    if job is None:
        raise ApplicationError(404, "job_not_found", "Job was not found")
    return _orm_to_read(job)

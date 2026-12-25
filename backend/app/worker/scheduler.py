import logging
from datetime import UTC, datetime

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import ApplicationError
from app.database.session import SessionLocal
from app.providers.adzuna import AdzunaClient
from app.services.jobs import get_job_provider, search_jobs

logger = logging.getLogger(__name__)


def collect_jobs_once(session: Session, settings: Settings | None = None) -> int:
    settings = settings or get_settings()
    if not settings.adzuna_api_enabled or not settings.adzuna_persistence_allowed:
        raise ApplicationError(
            403,
            "job_collection_not_permitted",
            "Scheduled Adzuna storage requires API mode and explicit storage permission",
        )
    provider = get_job_provider(settings)
    if not isinstance(provider, AdzunaClient):
        raise ApplicationError(503, "adzuna_provider_unavailable", "Adzuna provider is unavailable")
    result = search_jobs(
        session,
        title=settings.job_collection_query,
        keywords=None,
        location=settings.job_collection_location or None,
        country=settings.adzuna_country,
        page=1,
        page_size=20,
        settings=settings,
        provider=provider,
    )
    logger.info(
        "Scheduled job collection complete provider=adzuna returned=%s total=%s persisted=%s",
        len(result.jobs),
        result.total_results,
        result.persisted,
    )
    return len(result.jobs)


def _scheduled_collection() -> None:
    try:
        with SessionLocal() as session:
            collect_jobs_once(session)
    except Exception as exc:
        logger.exception("Scheduled job collection failed error=%s", type(exc).__name__)


def start_job_scheduler(settings: Settings | None = None) -> BackgroundScheduler | None:
    settings = settings or get_settings()
    if not settings.job_collection_enabled:
        return None
    if not settings.adzuna_api_enabled or not settings.adzuna_persistence_allowed:
        logger.warning(
            "Job scheduler remains disabled: enable Adzuna API and confirm permitted storage first"
        )
        return None
    try:
        get_job_provider(settings)
    except ApplicationError as exc:
        logger.warning("Job scheduler remains disabled: %s", exc.code)
        return None

    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        _scheduled_collection,
        trigger="interval",
        hours=settings.job_collection_interval_hours,
        id="adzuna-job-collection",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        misfire_grace_time=300,
        next_run_time=datetime.now(UTC),
    )
    scheduler.start()
    logger.info(
        "Job collection scheduler started interval_hours=%s",
        settings.job_collection_interval_hours,
    )
    return scheduler

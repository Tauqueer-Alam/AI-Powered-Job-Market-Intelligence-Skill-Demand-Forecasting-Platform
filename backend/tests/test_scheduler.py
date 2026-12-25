import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import ApplicationError
from app.worker.scheduler import collect_jobs_once, start_job_scheduler


def test_scheduler_is_disabled_without_explicit_storage_permission() -> None:
    settings = Settings(
        _env_file=None,
        job_collection_enabled=True,
        adzuna_api_enabled=True,
        adzuna_persistence_allowed=False,
        adzuna_app_id="test-id",
        adzuna_api_key="test-key",
    )

    assert start_job_scheduler(settings) is None


def test_collection_refuses_to_store_without_permission() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    settings = Settings(
        _env_file=None,
        adzuna_api_enabled=True,
        adzuna_persistence_allowed=False,
        adzuna_app_id="test-id",
        adzuna_api_key="test-key",
    )

    with Session(engine) as session:
        with pytest.raises(ApplicationError) as error:
            collect_jobs_once(session, settings)

    assert error.value.status_code == 403
    assert error.value.code == "job_collection_not_permitted"
    engine.dispose()

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect


def test_initial_migration_creates_schema(tmp_path, monkeypatch) -> None:
    database_path = tmp_path / "migration-test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+pysqlite:///{database_path.as_posix()}")
    config = Config("alembic.ini")

    command.upgrade(config, "head")
    engine = create_engine(f"sqlite+pysqlite:///{database_path.as_posix()}")
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    engine.dispose()

    assert "alembic_version" in tables
    assert {
        "users",
        "user_profiles",
        "companies",
        "jobs",
        "skills",
        "job_skills",
        "user_skills",
        "saved_jobs",
        "search_history",
        "skill_demand_snapshots",
        "salary_snapshots",
        "skill_demand_forecasts",
        "chat_sessions",
        "chat_messages",
        "user_sessions",
    }.issubset(tables)
    profile_columns = {column["name"] for column in inspector.get_columns("user_profiles")}
    assert {"full_name", "education", "experience", "career_interests"}.issubset(profile_columns)
    job_columns = {column["name"] for column in inspector.get_columns("jobs")}
    assert {"description_is_snippet", "source_url", "salary_is_predicted"}.issubset(job_columns)
    forecast_columns = {column["name"] for column in inspector.get_columns("skill_demand_forecasts")}
    assert "frequency" in forecast_columns

    command.downgrade(config, "base")
    engine = create_engine(f"sqlite+pysqlite:///{database_path.as_posix()}")
    assert inspect(engine).get_table_names() == ["alembic_version"]
    engine.dispose()
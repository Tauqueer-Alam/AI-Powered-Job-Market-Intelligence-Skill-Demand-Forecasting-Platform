from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def build_engine(database_url: str | None = None):
	return create_engine(database_url or get_settings().database_url, pool_pre_ping=True, hide_parameters=True)


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
	with SessionLocal() as session:
		yield session

__all__ = ["SessionLocal", "build_engine", "engine", "get_db"]

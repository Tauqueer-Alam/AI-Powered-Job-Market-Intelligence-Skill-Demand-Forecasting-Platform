from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
	pass


JSON_DOCUMENT = JSON().with_variant(JSONB(), "postgresql")

__all__ = ["Base", "JSON_DOCUMENT"]

"""Validate and import public job records without access to any account data."""
from datetime import UTC, datetime, timedelta
from typing import Literal
import base64
import math
import struct
from hashlib import sha256
from itertools import batched

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, select, update

from app.models import Company, Job, JobSkill, Skill
from app.models.entities import BoardObservation, JobEmbedding
from app.services.lifecycle import unique_items, work_details, record_checks
from app.assistant.minilm import REVISION
from app.nlp.extractor import EXTRACTION_METHOD, EXTRACTOR_VERSION
from app.nlp.taxonomy import SKILL_TAXONOMY
from app.providers.base import ProviderJob
from app.repositories.jobs import _insert, _normalized_company_name


SOURCES = {"greenhouse", "ashby", "lever", "youth4work"}


class Check(BaseModel):
    source: Literal["greenhouse", "ashby", "lever", "youth4work"]
    board: str = Field(min_length=1, max_length=80)
    status: Literal["complete", "failed", "partial", "sample"]
    listings: int = Field(ge=0)
    reason: str | None = Field(None, max_length=100)


class FeedItem(BaseModel):
    job: ProviderJob
    embedding: str | None = Field(None, max_length=2048)
    skills: dict[str, float] = Field(max_length=500)


class FeedBatch(BaseModel):
    checks: list[Check] = Field(default_factory=list, max_length=200)
    started_at: datetime | None = None
    items: list[FeedItem] = Field(max_length=100)
    boards: dict[str, int] = Field(default_factory=dict, max_length=100)

    @model_validator(mode="after")
    def validate_feed(self):
        known = {s.canonical_name for s in SKILL_TAXONOMY}
        now = datetime.now(UTC)
        if self.checks and (not self.started_at or not self.started_at.tzinfo
                            or not now - timedelta(hours=2) <= self.started_at <= now):
            raise ValueError("Invalid check time")
        ids = set()
        for item in self.items:
            job = item.job
            identity = job.source, job.source_job_id
            if identity in ids or job.source not in SOURCES or job.country_code != "IN":
                raise ValueError("Unexpected or repeated job")
            ids.add(identity)
            if item.embedding:
                vec = base64.b64decode(item.embedding, validate=True)
                if len(vec) != 1536 or not math.isclose(sum(n*n for n in struct.unpack("<384f", vec)), 1, abs_tol=.005):
                    raise ValueError("Expected a normalized MiniLM vector")
            if not job.posted_at or not job.posted_at.tzinfo or job.posted_at > now:
                raise ValueError("Expected a real publication timestamp")
            if not job.source_url or not job.source_url.startswith("https://"):
                raise ValueError("Missing job URL")
            if any(k not in known or not (0 <= v <= 1) for k, v in item.skills.items()):
                raise ValueError("Invalid skill evidence")
        if any(not board or len(board) > 80 or n < 0 for board, n in self.boards.items()):
            raise ValueError("Invalid board count")
        return self


def store_refresh(session, batch: FeedBatch, now):
    """Keep original job IDs, saved jobs and past postings intact. Only refresh changed skills."""
    items, boards = list(unique_items(session, batch.items)), batch.boards
    vectors = {(i.job.source, i.job.source_job_id): i.embedding for i in items if i.embedding}
    record_checks(session, batch.checks, now, batch.started_at)
    records = {(i.job.source, i.job.source_job_id): i.skills for i in items}
    dialect = session.get_bind().dialect.name
    existing = {
        (source, key): (job_id, version)
        for source, key, job_id, version in session.execute(select(
            Job.source, Job.source_job_id, Job.id, Job.source_metadata["feed_hash"].as_string()
        ).where(Job.source_job_id.in_([i.job.source_job_id for i in items]), Job.source.in_(SOURCES)))
    }
    changed, unchanged, names = [], [], {}
    for item in items:
        job = item.job
        fingerprint = sha256((EXTRACTOR_VERSION + item.model_dump_json()).encode()).hexdigest()
        previous = existing.get((job.source, job.source_job_id))
        if previous and previous[1] == fingerprint:
            unchanged.append(previous[0])
            continue
        name = (job.company_name or "").strip()
        normalized = _normalized_company_name(name)
        if name:
            names[normalized] = name
        values = job.model_dump(exclude={"company_name", "metadata"})
        mode, kind = work_details(job)
        values.update(
            work_mode=mode, employment_type=kind, missing_since=None, removed_at=None,
            source_metadata={**job.metadata, "feed_hash": fingerprint},
            last_seen_at=now,
            dedupe_hash=sha256(f"{job.source}:{job.source_job_id}".encode()).hexdigest(),
        )
        changed.append((normalized, values))
    if unchanged:
        session.execute(update(Job).where(Job.id.in_(unchanged)).values(last_seen_at=now, missing_since=None, removed_at=None))
    if names:
        session.execute(_insert(Company, dialect).values([
            dict(normalized_name=key, name=name) for key, name in names.items()
        ]).on_conflict_do_nothing(index_elements=["normalized_name"]))
    companies = dict(session.execute(select(Company.normalized_name, Company.id)
                                     .where(Company.normalized_name.in_(list(names)))).all())
    extracted, needed, embeddings = [], set(), []
    for chunk in batched(changed, 100):
        rows = [dict(values, company_id=companies.get(name)) for name, values in chunk]
        stmt = _insert(Job, dialect).values(rows)
        updates = {key: getattr(stmt.excluded, key) for key in rows[0]
                   if key not in {"source", "source_job_id", "dedupe_hash"}}
        jobs = session.scalars(stmt.on_conflict_do_update(
            index_elements=["source", "source_job_id"], set_={**updates, "updated_at": now}
        ).returning(Job)).all()
        for job in jobs:
            mentions = records[job.source, job.source_job_id]
            if vector := vectors.get((job.source, job.source_job_id)):
                embeddings.append(dict(job_id=job.id, vector=base64.b64decode(vector), model=REVISION, indexed_at=now))
            needed.update(mentions)
            explicit = job.source == "youth4work" and job.source_metadata.get("listed_skills")
            method = "listed_skills_and_title" if explicit else (
                "title_only" if job.description_is_snippet else EXTRACTION_METHOD
            )
            extracted.append((job.id, method, mentions))
    if extracted:
        session.execute(delete(JobEmbedding).where(JobEmbedding.job_id.in_([i[0] for i in extracted])))
    if embeddings:
        session.execute(_insert(JobEmbedding, dialect).values(embeddings))
    if needed:
        session.execute(_insert(Skill, dialect).values([
            dict(canonical_name=s.canonical_name, slug=s.canonical_slug, category=s.category, aliases=list(s.aliases))
            for s in SKILL_TAXONOMY if s.canonical_name in needed
        ]).on_conflict_do_nothing())
    skills = dict(session.execute(select(Skill.canonical_name, Skill.id)
                                  .where(Skill.canonical_name.in_(list(needed)))).all())
    if extracted:
        session.execute(delete(JobSkill).where(JobSkill.job_id.in_([row[0] for row in extracted])))
    links = [
        dict(job_id=job_id, skill_id=skills[name], confidence=confidence,
             extraction_method=method, extractor_version="title-v1" if method == "title_only" else EXTRACTOR_VERSION,
             extracted_at=now)
        for job_id, method, mentions in extracted for name, confidence in mentions.items()
    ]
    for chunk in batched(links, 500):
        session.execute(_insert(JobSkill, dialect).values(list(chunk)))
    if boards:
        stmt = _insert(BoardObservation, dialect).values([
            dict(day=now.date(), board=b, listings=n) for b, n in boards.items()
        ])
        session.execute(stmt.on_conflict_do_update(
            index_elements=["day", "board"], set_={"listings": stmt.excluded.listings}
        ))
    return len(changed)

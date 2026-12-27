from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID
from typing import Literal
from fastapi import HTTPException
from app.services.lifecycle import availability
from app.services.retrieval import infer_conditions, parse_search, require_skills, search_jobs

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.database.session import get_db
from app.models import Company, Job, JobSkill, SavedJob, Skill, User
from app.repositories.jobs import _insert
from app.routers.deps import get_current_user
from app.schemas.common import JobRead
from app.services.analytics import AnalyticsFilters, ExperienceLevel, matching_job_ids
from app.services.jobs import _orm_to_read, get_job

router = APIRouter(tags=["jobs"])


class LibraryPage(BaseModel):
    jobs: list[JobRead]
    total_results: int
    page: int
    page_size: int
    interpreted: list[str] = []


@router.get("/library")
def library(
    start_date: date | None = None,
    end_date: date | None = None,
    q: str = Query("", max_length=200),
    role: str | None = Query(None, max_length=200),
    experience_level: ExperienceLevel | None = None,
    location: str = Query("", max_length=240),
    country: str | None = Query(None, pattern="^[A-Za-z]{2}$"),
    paid_only: bool = False,
    recently_seen: bool = False,
    exact_location: bool = False,
    skill: str = Query("", max_length=400),
    job_type: Literal["internship", "full-time", "part-time"] | None = None,
    work_mode: Literal["remote", "hybrid", "on-site"] | None = None,
    status: Literal["active", "expired", "removed", "unverified"] | None = None,
    salary_min: int | None = Query(None, ge=0, le=10**12),
    salary_max: int | None = Query(None, ge=0, le=10**12),
    semantic: bool = False,
    page: int = Query(1, ge=1, le=10000),
    page_size: int = Query(12, ge=1, le=50),
    session: Session = Depends(get_db),
) -> LibraryPage:
    if (start_date and end_date and end_date < start_date) or (
            salary_min is not None and salary_max is not None and salary_min > salary_max):
        raise HTTPException(422, detail="Check the minimum and maximum dates or salaries.")
    term, names = q.strip(), [s.strip() for s in skill.split(",") if s.strip()]
    interpreted = []
    if semantic and term:
        term, inferred_mode, inferred_type = infer_conditions(term)
        term, city, level, skills = parse_search(term)
        interpreted = [v for v in (term, city if not location else None, level if not experience_level else None,
                       inferred_type if not job_type else None, inferred_mode if not work_mode else None,
                       *skills) if v]
        work_mode = work_mode or inferred_mode
        job_type = job_type or inferred_type
        location = location or city
        experience_level = experience_level or level
        names.extend(skills)
    if len(names) > 12:
        raise HTTPException(422, detail="Choose up to 12 skills.")
    filters = AnalyticsFilters(role=role, location=location, country=country, experience_level=experience_level,
                               start_date=start_date, end_date=end_date)
    query = select(Job).where(Job.id.in_(matching_job_ids(session, filters, exact_location=exact_location)))
    if recently_seen:
        query = query.where(Job.last_seen_at >= datetime.now(UTC) - timedelta(hours=48))
    if start_date:
        query = query.where(Job.posted_at >= datetime.combine(start_date, time.min, tzinfo=UTC))
    if end_date:
        query = query.where(Job.posted_at <= datetime.combine(end_date, time.max, tzinfo=UTC))
    if job_type:
        query = query.where(func.lower(func.replace(func.replace(Job.employment_type, "-", ""), " ", ""))
                            == job_type.replace("-", ""))
    if work_mode:
        query = query.where(Job.work_mode == work_mode)
    if status:
        query = query.where(availability() == status)
    if salary_min is not None:
        query = query.where(func.coalesce(Job.salary_max, Job.salary_min) >= salary_min)
    if salary_max is not None:
        query = query.where(func.coalesce(Job.salary_min, Job.salary_max) <= salary_max)
    if paid_only or salary_min is not None or salary_max is not None:
        query = query.where(Job.salary_currency == "INR", Job.salary_period == "year",
                            Job.salary_is_predicted.is_(False),
                            or_(Job.salary_min.is_not(None), Job.salary_max.is_not(None)))
    query = require_skills(query, names)
    if term:
        query = search_jobs(session, query, term, semantic=semantic)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.scalars(
        query.options(selectinload(Job.company))
        .order_by(Job.posted_at.desc().nullslast(), Job.id)
        .offset((page - 1) * page_size).limit(page_size)
    )
    return LibraryPage(jobs=[_orm_to_read(row) for row in rows], total_results=total,
                       page=page, page_size=page_size, interpreted=interpreted)


@router.get("/saved")
def saved_jobs(
    user: User = Depends(get_current_user), session: Session = Depends(get_db),
) -> list[JobRead]:
    jobs = session.scalars(
        select(Job).join(SavedJob).options(selectinload(Job.company))
        .where(SavedJob.user_id == user.id)
        .order_by(SavedJob.created_at.desc(), Job.id)
    )
    return [_orm_to_read(job) for job in jobs]


@router.put("/saved/{job_id}")
def save_job(
    job_id: UUID, user: User = Depends(get_current_user), session: Session = Depends(get_db),
) -> JobRead:
    job = get_job(session, job_id)
    session.execute(
        _insert(SavedJob, session.get_bind().dialect.name)
        .values(user_id=user.id, job_id=job_id).on_conflict_do_nothing()
    )
    session.commit()
    return job


@router.delete("/saved/{job_id}", status_code=204)
def remove_saved_job(
    job_id: UUID, user: User = Depends(get_current_user), session: Session = Depends(get_db),
) -> Response:
    session.execute(delete(SavedJob).where(SavedJob.user_id == user.id, SavedJob.job_id == job_id))
    session.commit()
    return Response(status_code=204)

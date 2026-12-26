from fastapi import APIRouter, Depends
from fastapi import Query
from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ApplicationError
from app.database.session import get_db
from app.models import Job, JobSkill, Skill, User
from app.routers.deps import get_current_user
from app.schemas.forecasting import DemandedSkill, SkillGapRequest, SkillGapResponse
from app.services.markets import market_conditions
from app.services.skill_analysis import build_skill_gap_report

router = APIRouter(tags=["skills"])


@router.get("", response_model=list[DemandedSkill])
def demanded_skills(
    location: str | None = Query(None, max_length=160),
    limit: int = Query(default=50, ge=1, le=100),
    session: Session = Depends(get_db),
) -> list[DemandedSkill]:
    rows = session.execute(
        select(
            Skill.id,
            Skill.canonical_name,
            Skill.category,
            func.count(distinct(JobSkill.job_id)).label("job_count"),
        )
        .join(JobSkill, JobSkill.skill_id == Skill.id)
        .join(Job, Job.id == JobSkill.job_id)
        .where(Job.source != "demo", *market_conditions(location))
        .group_by(Skill.id, Skill.canonical_name, Skill.category)
        .order_by(func.count(distinct(JobSkill.job_id)).desc(), Skill.canonical_name.asc())
        .limit(limit)
    ).all()
    return [
        DemandedSkill(skill_id=skill_id, skill=name, category=category, job_count=int(count))
        for skill_id, name, category, count in rows
    ]


@router.post("/gap", response_model=SkillGapResponse)
def skill_gap_report(
    payload: SkillGapRequest,
    session: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SkillGapResponse:
    if payload.existing_skills is None and current_user.profile is None and not current_user.skills:
        raise ApplicationError(
            422,
            "user_skills_required",
            "Provide existing_skills or add skills to your profile before requesting a skill gap report",
        )
    return build_skill_gap_report(
        session,
        current_user,
        target_role=payload.target_role,
        location=payload.location,
        existing_skills=payload.existing_skills,
        minimum_role_jobs=payload.minimum_role_jobs,
    )


@router.get("/vocabulary")
def resume_vocabulary():
    from app.nlp.taxonomy import SKILL_TAXONOMY
    return [{"skill": d.canonical_name, "aliases": d.all_aliases} for d in SKILL_TAXONOMY]


@router.post("/gap/preview", response_model=SkillGapResponse)
def guest_skill_gap(payload: SkillGapRequest, session: Session = Depends(get_db)):
    return build_skill_gap_report(
        session, None, target_role=payload.target_role, location=payload.location,
        existing_skills=payload.existing_skills or [], minimum_role_jobs=3,
    )

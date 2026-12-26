from sqlalchemy import and_, distinct, func, select
from sqlalchemy.orm import Session

from app.services.markets import market_conditions
from app.models import Job, JobSkill, Skill, User
from app.nlp.taxonomy import resolve_skill
from app.schemas.forecasting import (
    RoleSkillComparisonResponse,
    RoleSkillDemand,
    RoleSkillGroup,
    SkillCombination,
    SkillCombinationResponse,
    SkillGapItem,
    SkillGapResponse,
)


def compare_skill_demand_by_role(
    session: Session,
    *,
    role: str | None = None,
    location: str | None = None,
    minimum_jobs: int = 1,
    limit: int = 20,
    skills_per_role: int = 10,
) -> RoleSkillComparisonResponse:
    filters = [Job.source != "demo"]
    if role:
        filters.append(Job.title.icontains(role.strip(), autoescape=True))
    if location:
        filters.extend(market_conditions(location))

    role_rows = session.execute(
        select(Job.title, func.count(distinct(Job.id)).label("job_count"))
        .where(*filters)
        .group_by(Job.title)
        .having(func.count(distinct(Job.id)) >= minimum_jobs)
        .order_by(func.count(distinct(Job.id)).desc(), Job.title.asc())
        .limit(limit)
    ).all()
    groups: list[RoleSkillGroup] = []
    total_jobs = 0
    for role_title, role_job_count in role_rows:
        total_jobs += int(role_job_count)
        skill_rows = session.execute(
            select(
                Skill.canonical_name,
                Skill.category,
                func.count(distinct(JobSkill.job_id)).label("job_count"),
            )
            .join(JobSkill, JobSkill.skill_id == Skill.id)
            .join(Job, Job.id == JobSkill.job_id)
            .where(*filters, Job.title == role_title)
            .group_by(Skill.id, Skill.canonical_name, Skill.category)
            .order_by(func.count(distinct(JobSkill.job_id)).desc(), Skill.canonical_name.asc())
            .limit(skills_per_role)
        ).all()
        skill_sample = int(
            session.scalar(
                select(func.count(distinct(JobSkill.job_id)))
                .join(Job, Job.id == JobSkill.job_id)
                .where(*filters, Job.title == role_title)
            )
            or 0
        )
        skills = [
            RoleSkillDemand(
                skill=name,
                category=category,
                job_count=int(count),
                share_of_role_jobs_with_skills=round(int(count) / skill_sample, 4) if skill_sample else 0.0,
            )
            for name, category, count in skill_rows
        ]
        groups.append(
            RoleSkillGroup(
                role=role_title,
                role_job_sample_size=int(role_job_count),
                role_skill_sample_size=skill_sample,
                skills=skills,
            )
        )
    return RoleSkillComparisonResponse(
        groups=groups,
        role_count=len(groups),
        total_job_sample_size=total_jobs,
        limitation="Role groups use exact posted job titles; skill shares use only jobs with extracted skill associations.",
    )


def skill_combinations(
    session: Session,
    *,
    role: str | None = None,
    location: str | None = None,
    limit: int = 20,
    minimum_co_occurrence: int = 2,
) -> SkillCombinationResponse:
    filters = [Job.source != "demo"]
    if role:
        filters.append(Job.title.icontains(role.strip(), autoescape=True))
    if location:
        filters.extend(market_conditions(location))

    left = JobSkill.__table__.alias("left_job_skill")
    right = JobSkill.__table__.alias("right_job_skill")
    left_skill = Skill.__table__.alias("left_skill")
    right_skill = Skill.__table__.alias("right_skill")
    query = (
        select(
            left_skill.c.canonical_name,
            left_skill.c.category,
            right_skill.c.canonical_name,
            right_skill.c.category,
            func.count(distinct(Job.id)).label("co_count"),
        )
        .select_from(Job)
        .join(left, left.c.job_id == Job.id)
        .join(right, and_(right.c.job_id == Job.id, left.c.skill_id != right.c.skill_id))
        .join(left_skill, left_skill.c.id == left.c.skill_id)
        .join(right_skill, right_skill.c.id == right.c.skill_id)
        .where(*filters, left_skill.c.canonical_name < right_skill.c.canonical_name)
        .group_by(left_skill.c.id, left_skill.c.canonical_name, left_skill.c.category,
                  right_skill.c.id, right_skill.c.canonical_name, right_skill.c.category)
        .having(func.count(distinct(Job.id)) >= minimum_co_occurrence)
        .order_by(func.count(distinct(Job.id)).desc(), left_skill.c.canonical_name, right_skill.c.canonical_name)
        .limit(limit)
    )
    rows = session.execute(query).all()
    skill_sample = int(
        session.scalar(
            select(func.count(distinct(JobSkill.job_id)))
            .join(Job, Job.id == JobSkill.job_id)
            .where(*filters)
        )
        or 0
    )
    job_sample = int(session.scalar(select(func.count(Job.id)).where(*filters)) or 0)
    return SkillCombinationResponse(
        sample_size=job_sample,
        jobs_with_skill_data=skill_sample,
        combinations=[
            SkillCombination(
                first_skill=first_name,
                first_category=first_category,
                second_skill=second_name,
                second_category=second_category,
                co_occurring_job_count=int(count),
                share_of_skill_bearing_jobs=round(int(count) / skill_sample, 4) if skill_sample else 0.0,
            )
            for first_name, first_category, second_name, second_category, count in rows
        ],
        limitation="Co-occurrence means both extracted skills are attached to the same persisted non-demo job; it does not imply causation.",
    )


def _normalize_skill_name(value: str) -> str:
    definition = resolve_skill(value)
    return definition.canonical_name if definition else value.strip().casefold()


def build_skill_gap_report(
    session: Session,
    user: User | None,
    *,
    target_role: str,
    existing_skills: list[str] | None = None,
    minimum_role_jobs: int = 3,
    location: str | None = None,
) -> SkillGapResponse:
    role_filter = target_role.strip()
    role_conditions = [Job.source != "demo", Job.title.icontains(role_filter, autoescape=True)]
    role_conditions.extend(market_conditions(location))
    role_job_count = int(session.scalar(select(func.count(Job.id)).where(*role_conditions)) or 0)
    skill_sample = int(
        session.scalar(
            select(func.count(distinct(JobSkill.job_id)))
            .join(Job, Job.id == JobSkill.job_id)
            .where(*role_conditions)
        )
        or 0
    )
    if existing_skills is None:
        user_skill_names = [link.skill.canonical_name for link in user.skills] if user else []
    else:
        user_skill_names = existing_skills
    normalized_user_skills = sorted({_normalize_skill_name(value) for value in user_skill_names if value.strip()})

    required_rows = session.execute(
        select(
            Skill.id,
            Skill.canonical_name,
            Skill.category,
            func.count(distinct(JobSkill.job_id)).label("job_count"),
        )
        .join(JobSkill, JobSkill.skill_id == Skill.id)
        .join(Job, Job.id == JobSkill.job_id)
        .where(*role_conditions)
        .group_by(Skill.id, Skill.canonical_name, Skill.category)
        .order_by(func.count(distinct(JobSkill.job_id)).desc(), Skill.canonical_name.asc())
    ).all()
    matched = sorted(row.canonical_name for row in required_rows if _normalize_skill_name(row.canonical_name) in normalized_user_skills)
    missing: list[SkillGapItem] = []
    for row in required_rows:
        if _normalize_skill_name(row.canonical_name) in normalized_user_skills:
            continue
        share = round(int(row.job_count) / skill_sample, 4) if skill_sample else 0.0
        priority = "high" if share >= 0.5 else "medium" if share >= 0.2 else "low"
        missing.append(
            SkillGapItem(
                skill_id=row.id,
                skill=row.canonical_name,
                category=row.category,
                job_count=int(row.job_count),
                demand_share=share,
                priority=priority,
            )
        )
    return SkillGapResponse(
        status="ok" if skill_sample >= minimum_role_jobs else "insufficient_role_data",
        target_role=role_filter,
        user_skills=normalized_user_skills,
        matched_skills=matched,
        missing_skills=missing,
        role_job_sample_size=role_job_count,
        role_skill_sample_size=skill_sample,
        minimum_role_jobs=minimum_role_jobs,
        limitation=(
            "Required skills and priorities are calculated from extracted skills on matching non-demo job records. "
            "Priority reflects within-sample job share, not a guarantee of employer requirements."
        ),
    )

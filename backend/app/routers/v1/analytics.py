from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.analytics import (
    AnalyticsOverview,
    DistributionResponse,
    EmergingSkillsResponse,
    JobTrendResponse,
    SalaryAnalysisResponse,
    SkillDemandResponse,
    DataSourceStatsResponse,
)
from app.schemas.forecasting import RoleSkillComparisonResponse, SkillCombinationResponse
from app.services.analytics import (
    AnalyticsFilters,
    distribution,
    emerging_skills,
    job_trends as get_job_trends,
    overview,
    salary_analysis,
    salary_comparison,
    skill_demand,
    data_source_stats,
)
from app.services.skill_analysis import compare_skill_demand_by_role, skill_combinations

router = APIRouter(tags=["analytics"])


def analytics_filters(
    country: str | None = Query(default=None, pattern="^[A-Za-z]{2}$"),
    location: str | None = Query(default=None, max_length=160),
    role: str | None = Query(default=None, max_length=200),
    experience_level: Literal["entry", "mid", "senior", "lead", "executive", "unspecified"] | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> AnalyticsFilters:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date must be on or before end_date")
    return AnalyticsFilters(
        country=country,
        location=location,
        role=role,
        experience_level=experience_level,
        start_date=start_date,
        end_date=end_date,
    )


Filters = Depends(analytics_filters)


@router.get("/overview", response_model=AnalyticsOverview)
def analytics_overview(
    filters: AnalyticsFilters = Filters,
    session: Session = Depends(get_db),
) -> AnalyticsOverview:
    return overview(session, filters)


@router.get("/skills", response_model=SkillDemandResponse)
def skills_demand(
    filters: AnalyticsFilters = Filters,
    category: str | None = Query(default=None, max_length=80, description="Technical Skills, Soft Skills or an exact skill category"),
    limit: int = Query(default=20, ge=1, le=100),
    include_all: bool = Query(default=False, description="Return every skill found in the matched listings, ignoring limit"),
    session: Session = Depends(get_db),
) -> SkillDemandResponse:
    return skill_demand(session, filters, category=category, limit=None if include_all else limit)


@router.get("/programming-languages", response_model=SkillDemandResponse)
def programming_language_demand(
    filters: AnalyticsFilters = Filters,
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_db),
) -> SkillDemandResponse:
    return skill_demand(
        session,
        filters,
        category="Programming Languages",
        limit=limit,
    )


@router.get("/roles", response_model=DistributionResponse)
def role_distribution(
    filters: AnalyticsFilters = Filters,
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_db),
) -> DistributionResponse:
    return distribution(session, filters, dimension="role", limit=limit)


@router.get("/locations", response_model=DistributionResponse)
def location_distribution(
    filters: AnalyticsFilters = Filters,
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_db),
) -> DistributionResponse:
    return distribution(session, filters, dimension="location", limit=limit)


@router.get("/companies", response_model=DistributionResponse)
def company_distribution(
    filters: AnalyticsFilters = Filters,
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_db),
) -> DistributionResponse:
    return distribution(session, filters, dimension="company", limit=limit)


@router.get("/salaries", response_model=SalaryAnalysisResponse)
def salary_distribution(
    filters: AnalyticsFilters = Filters,
    session: Session = Depends(get_db),
) -> SalaryAnalysisResponse:
    return salary_analysis(session, filters)


@router.get("/salaries/compare")
def compare_reported_salaries(
    dimension: Literal["role", "experience", "location", "skill", "company"] = "role",
    filters: AnalyticsFilters = Filters,
    session: Session = Depends(get_db),
):
    return salary_comparison(session, filters, dimension)


@router.get("/experience", response_model=DistributionResponse)
def experience_distribution(
    filters: AnalyticsFilters = Filters,
    session: Session = Depends(get_db),
) -> DistributionResponse:
    return distribution(session, filters, dimension="experience", limit=20)


@router.get("/trends", response_model=JobTrendResponse)
def job_trends(
    filters: AnalyticsFilters = Filters,
    interval: Literal["daily", "weekly", "monthly"] = "monthly",
    include_sources: bool = False,
    session: Session = Depends(get_db),
) -> JobTrendResponse:
    return get_job_trends(session, filters, interval=interval, include_sources=include_sources)



@router.get("/data-sources", response_model=DataSourceStatsResponse)
def analytics_data_sources(session: Session = Depends(get_db)) -> DataSourceStatsResponse:
    return data_source_stats(session)

@router.get("/emerging-skills", response_model=EmergingSkillsResponse)
def emerging_skill_analysis(
    filters: AnalyticsFilters = Filters,
    minimum_skill_sample_size: int = Query(default=5, ge=1, le=10000),
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_db),
) -> EmergingSkillsResponse:
    from datetime import timedelta
    yesterday = datetime.now(UTC).date() - timedelta(days=1)
    effective_end = min(filters.end_date or yesterday, yesterday)
    if not filters.start_date and effective_end.toordinal() < 60:
        raise HTTPException(status_code=422, detail="The end date must allow two full comparison windows")
    if filters.start_date and (effective_end - filters.start_date).days < 1:
        raise HTTPException(
            status_code=422,
            detail="emerging-skill comparison requires a date range spanning at least two days",
        )
    return emerging_skills(
        session,
        filters,
        minimum_skill_sample_size=minimum_skill_sample_size,
        limit=limit,
    )


@router.get("/skill-roles", response_model=RoleSkillComparisonResponse)
def skill_demand_by_role(
    role: str | None = Query(default=None, max_length=200),
    location: str | None = Query(default=None, max_length=160),
    minimum_jobs: int = Query(default=1, ge=1, le=10000),
    limit: int = Query(default=20, ge=1, le=100),
    skills_per_role: int = Query(default=10, ge=1, le=50),
    session: Session = Depends(get_db),
) -> RoleSkillComparisonResponse:
    return compare_skill_demand_by_role(
        session,
        role=role,
        location=location,
        minimum_jobs=minimum_jobs,
        limit=limit,
        skills_per_role=skills_per_role,
    )


@router.get("/skill-combinations", response_model=SkillCombinationResponse)
def co_occurring_skills(
    role: str | None = Query(default=None, max_length=200),
    location: str | None = Query(default=None, max_length=160),
    minimum_co_occurrence: int = Query(default=2, ge=1, le=10000),
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_db),
) -> SkillCombinationResponse:
    return skill_combinations(
        session,
        role=role,
        location=location,
        limit=limit,
        minimum_co_occurrence=minimum_co_occurrence,
    )


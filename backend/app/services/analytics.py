from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
import re
from typing import Literal

import numpy as np
import pandas as pd
from sqlalchemy import Select, and_, distinct, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.services.markets import market_conditions
from app.nlp.taxonomy import CATEGORY_NAMES
from app.core.config import get_settings
from app.models.entities import BoardObservation, JobEmbedding, FeedCheck
from app.services.evidence import UNDATED_SOURCES, panel_days, coverage
from app.services.lifecycle import availability
from app.models import Company, Job, JobSkill, Skill
from app.schemas.analytics import (
    AnalyticsMetadata,
    AnalyticsOverview,
    DistributionItem,
    DistributionResponse,
    EmergingSkillItem,
    EmergingSkillsResponse,
    JobTrendResponse,
    SalaryAnalysisResponse,
    SalaryBand,
    SkillDemandItem,
    SkillDemandResponse,
    TrendPoint,
    PeriodSummary,
    SourceTrend,
    VerifiedSalarySummary,
    ProviderSourceStat,
    DataSourceStatsResponse,
)

ExperienceLevel = Literal["entry", "mid", "senior", "lead", "executive", "unspecified"]
TECHNICAL_CATEGORIES = tuple(name for name in CATEGORY_NAMES if name != "Soft Skills")

_LEVEL_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("executive", (r"\bexecutive\b", r"\bdirector\b", r"\bvice president\b", r"\bvp\b", r"\bchief\b")),
    ("lead", (r"\blead\b", r"\bprincipal\b", r"\bstaff\b")),
    ("senior", (r"\bsenior\b", r"\bsr\.?\b")),
    ("mid", (r"\bmid[- ]level\b", r"\bintermediate\b")),
    ("entry", (r"\bfresher[s]?\b", r"\bjunior\b", r"\bjr\.?\b", r"\bentry[- ]level\b", r"\bgraduate\b", r"\bintern(ship)?\b")),
)
_LEVEL_LABELS = {
    "entry": "Entry-level / Junior",
    "mid": "Mid-level",
    "senior": "Senior",
    "lead": "Lead / Principal / Staff",
    "executive": "Executive / Director",
    "unspecified": "Unspecified",
}


@dataclass(frozen=True, slots=True)
class AnalyticsFilters:
    location: str | None = None
    role: str | None = None
    experience_level: ExperienceLevel | None = None
    start_date: date | None = None
    end_date: date | None = None
    country: str | None = None

    def as_dict(self) -> dict[str, str | int | None]:
        return {
            "location": self.location,
            "country": self.country,
            "role": self.role,
            "experience_level": self.experience_level,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
        }


def classify_experience(title: str | None, description: str | None, is_snippet: bool) -> str:
    text = (title or "")
    for level, patterns in _LEVEL_PATTERNS:
        if any(re.search(pattern, text.casefold()) for pattern in patterns):
            return level
    if description and not is_snippet:
        text += " " + description
    normalized = text.casefold()
    for level, patterns in _LEVEL_PATTERNS:
        if any(re.search(pattern, normalized) for pattern in patterns):
            return level
    return "unspecified"


def _base_filters(filters: AnalyticsFilters, *, exact_location: bool = False) -> list:
    conditions = [Job.source != "demo"]
    conditions.extend(market_conditions(filters.location, filters.country, exact=exact_location))
    if filters.start_date or filters.end_date:
        conditions.append(Job.source.not_in(UNDATED_SOURCES))
    if filters.role:
        conditions.append(Job.title.icontains(filters.role.strip(), autoescape=True))
    return conditions


def _rows_statement(*, descriptions: bool = False) -> Select:
    return select(
        Job.id.label("id"),
        Job.source.label("source"),
        Job.title.label("title"),
        Job.location.label("location"),
        Job.country_code.label("country_code"),
        Job.company_id.label("company_id"),
        Company.name.label("company_name"),
        Job.salary_min.label("salary_min"),
        Job.salary_max.label("salary_max"),
        Job.salary_currency.label("salary_currency"),
        Job.salary_period.label("salary_period"),
        Job.salary_is_predicted.label("salary_is_predicted"),
        Job.posted_at.label("posted_at"),
        *([Job.description.label("description")] if descriptions else []),
        Job.description_is_snippet.label("description_is_snippet"),
    ).select_from(Job).outerjoin(Company, Job.company_id == Company.id)


def matching_job_ids(session: Session, filters: AnalyticsFilters, *, exact_location: bool = False) -> Select:
    """Use the same title, market and experience rules in analytics and job drill-downs."""
    conditions = _base_filters(filters, exact_location=exact_location)
    scope_ids = select(Job.id).where(*conditions)

    if filters.experience_level:
        base_rows = session.execute(_rows_statement(descriptions=True).where(*conditions)).mappings().all()
        base_frame = pd.DataFrame([dict(row) for row in base_rows])
        if not base_frame.empty:
            levels = base_frame.apply(
                lambda row: classify_experience(
                    row["title"], row["description"], bool(row["description_is_snippet"])
                ),
                axis=1,
            )
            selected_ids = base_frame.loc[levels == filters.experience_level, "id"].tolist()
        else:
            selected_ids = []
        scope_ids = select(Job.id).where(Job.id.in_(selected_ids))
    return scope_ids


def _load_scope(session: Session, filters: AnalyticsFilters, *, classify: bool = False) -> tuple[pd.DataFrame, Select, int]:
    scope_ids = matching_job_ids(session, filters)
    undated_count = int(
        session.scalar(
            select(func.count(Job.id)).where(
                Job.id.in_(scope_ids),
                Job.posted_at.is_(None),
            )
        )
        or 0
    )
    statement = _rows_statement(descriptions=classify).where(Job.id.in_(scope_ids))
    if filters.start_date:
        statement = statement.where(
            Job.posted_at >= datetime.combine(filters.start_date, time.min, tzinfo=UTC)
        )
    if filters.end_date:
        statement = statement.where(
            Job.posted_at <= datetime.combine(filters.end_date, time.max, tzinfo=UTC)
        )
    rows = session.execute(statement).mappings().all()
    frame = pd.DataFrame([dict(row) for row in rows])
    if frame.empty:
        frame = pd.DataFrame(
            columns=[
                "id", "source", "title", "location", "company_id", "company_name", "salary_min",
                "salary_max", "salary_currency", "salary_period", "salary_is_predicted",
                "posted_at", "description", "description_is_snippet",
            ]
        )
    if not frame.empty:
        frame["posted_at"] = pd.to_datetime(frame["posted_at"], utc=True, errors="coerce")
    if classify and not frame.empty:
        frame["experience_level"] = frame.apply(
            lambda row: classify_experience(
                row["title"], row["description"], bool(row["description_is_snippet"])
            ),
            axis=1,
        )
    else:
        frame["experience_level"] = pd.Series(dtype="object")
    return frame, scope_ids, undated_count


def _metadata(
    frame: pd.DataFrame,
    filters: AnalyticsFilters,
    undated_count: int,
) -> AnalyticsMetadata:
    dated = frame["posted_at"].dropna() if not frame.empty else pd.Series(dtype="datetime64[ns, UTC]")
    observed_start = dated.min().date() if not dated.empty else None
    observed_end = dated.max().date() if not dated.empty else None
    return AnalyticsMetadata(
        sample_size=len(frame),
        dated_sample_size=int(dated.shape[0]),
        undated_sample_size=undated_count,
        requested_start_date=filters.start_date,
        requested_end_date=filters.end_date,
        observed_start_date=observed_start,
        observed_end_date=observed_end,
        filters=filters.as_dict(),
        generated_at=datetime.now(UTC),
    )


def _scope_job_ids(frame: pd.DataFrame) -> list:
    return frame["id"].tolist() if not frame.empty else []


def _weekly_growth(session: Session) -> dict:
    """Use the most recent comparable week, even when a newer check has no baseline."""
    current = BoardObservation
    prior = aliased(BoardObservation)
    prior_day = (
        func.date(current.day, "-7 days")
        if session.get_bind().dialect.name == "sqlite"
        else current.day - 7
    )
    # Joining the two dates by board keeps confirmed zero counts and excludes failed checks.
    comparison = session.execute(
        select(current.day, func.count(), func.sum(prior.listings), func.sum(current.listings))
        .select_from(current)
        .join(prior, and_(prior.day == prior_day, prior.board == current.board))
        .group_by(current.day)
        .having(func.sum(prior.listings) > 0)
        .order_by(current.day.desc())
        .limit(1)
    ).first()
    if comparison is None:
        return {"growth_as_of": session.scalar(select(func.max(current.day)))}

    day, boards, before, after = comparison
    return {
        "growth_status": "matched_boards_weekly",
        "growth_as_of": day,
        "growth_boards": boards,
        "growth_previous": before,
        "growth_current": after,
        "job_growth_percent": round((after - before) * 100 / before, 2),
    }


def overview(session: Session, filters: AnalyticsFilters) -> AnalyticsOverview:
    frame, scope_ids, undated_count = _load_scope(session, filters)
    ids = _scope_job_ids(frame)
    total_jobs, total_companies = session.execute(
        select(func.count(Job.id), func.count(distinct(Job.company_id))).where(Job.id.in_(ids))
    ).one() if ids else (0, 0)
    jobs_with_skill_data = int(
        session.scalar(
            select(func.count(distinct(JobSkill.job_id))).where(JobSkill.job_id.in_(ids))
        )
        or 0
    ) if ids else 0
    coverage = jobs_with_skill_data / total_jobs if total_jobs else None
    # Board totals cannot be filtered by posting date or individual job attributes.
    growth = _weekly_growth(session) if filters == AnalyticsFilters() else {}

    return AnalyticsOverview(
        metadata=_metadata(frame, filters, undated_count),
        total_jobs=int(total_jobs),
        total_companies=int(total_companies),
        total_locations=frame["location"].nunique(),
        total_skills=session.scalar(select(func.count(distinct(JobSkill.skill_id))).where(JobSkill.job_id.in_(ids))) if ids else 0,
        snippet_jobs=int(frame["description_is_snippet"].sum()),
        countries=sorted(frame["country_code"].dropna().unique()) if ids else [],
        jobs_with_skill_data=jobs_with_skill_data,
        skill_extraction_coverage=coverage,
        **growth,
    )


def distribution(
    session: Session,
    filters: AnalyticsFilters,
    *,
    dimension: Literal["role", "location", "company", "experience"],
    limit: int = 20,
) -> DistributionResponse:
    frame, _, undated_count = _load_scope(session, filters, classify=dimension == "experience")
    ids = _scope_job_ids(frame)
    missing_count = 0
    result: list[DistributionItem]
    if dimension == "experience":
        values = frame["experience_level"].map(_LEVEL_LABELS)
        counts = values.value_counts(dropna=False)
        ordered_counts = (
            counts.rename_axis("label")
            .reset_index(name="count")
            .sort_values(["count", "label"], ascending=[False, True], kind="stable")
            .head(limit)
        )
        result = [
            DistributionItem(label=str(row.label), count=int(row.count))
            for row in ordered_counts.itertuples(index=False)
        ]
    elif ids:
        if dimension == "role":
            label_column = Job.title
        elif dimension == "location":
            label_column = Job.location
        else:
            label_column = Company.name
        base_query = select(label_column.label("label"), func.count(Job.id).label("count"))
        if dimension == "company":
            base_query = base_query.outerjoin(Company, Job.company_id == Company.id)
        grouped = (
            base_query.where(Job.id.in_(ids))
            .group_by(label_column)
            .order_by(func.count(Job.id).desc(), label_column.asc())
        )
        missing_count = int(
            session.scalar(
                select(func.count(Job.id))
                .select_from(Job)
                .outerjoin(Company, Job.company_id == Company.id)
                .where(Job.id.in_(ids), label_column.is_(None))
            )
            or 0
        )
        result = [
            DistributionItem(label=str(label), count=int(count))
            for label, count in session.execute(grouped.limit(limit)).all()
            if label is not None
        ]
    else:
        result = []
    return DistributionResponse(
        metadata=_metadata(frame, filters, undated_count),
        distribution=result,
        missing_count=missing_count,
    )


def skill_demand(
    session: Session,
    filters: AnalyticsFilters,
    *,
    category: str | None = None,
    limit: int | None = 20,
) -> SkillDemandResponse:
    frame, _, undated_count = _load_scope(session, filters)
    ids = _scope_job_ids(frame)
    if not ids:
        return SkillDemandResponse(
            metadata=_metadata(frame, filters, undated_count),
            jobs_with_skill_data=0,
            distribution=[],
        )
    conditions = [JobSkill.job_id.in_(ids)]
    if category == "Technical Skills":
        conditions.append(Skill.category.in_(TECHNICAL_CATEGORIES))
    elif category == "Web Development":
        conditions.append(Skill.category.in_(("Frontend Development", "Backend Development")))
    elif category:
        conditions.append(Skill.category == category)
    rows = session.execute(
        select(Skill.canonical_name, Skill.category, func.count(distinct(JobSkill.job_id)).label("job_count"))
        .join(JobSkill, JobSkill.skill_id == Skill.id)
        .where(*conditions)
        .group_by(Skill.id, Skill.canonical_name, Skill.category)
        .order_by(func.count(distinct(JobSkill.job_id)).desc(), Skill.canonical_name)
        .limit(limit)
    ).all()
    jobs_with_skills = int(
        session.scalar(select(func.count(distinct(JobSkill.job_id))).where(JobSkill.job_id.in_(ids))) or 0
    )
    return SkillDemandResponse(
        metadata=_metadata(frame, filters, undated_count),
        jobs_with_skill_data=jobs_with_skills,
        distribution=[
            SkillDemandItem(skill=name, category=category_name, job_count=int(count))
            for name, category_name, count in rows
        ],
    )


def salary_analysis(session: Session, filters: AnalyticsFilters) -> SalaryAnalysisResponse:
    frame, _, undated_count = _load_scope(session, filters)
    if frame.empty:
        salaries = frame.copy()
    else:
        salaries = frame.loc[frame["salary_min"].notna() | frame["salary_max"].notna()].copy()
    groups: list[SalaryBand] = []
    for (currency, period, predicted), group in salaries.groupby(
        ["salary_currency", "salary_period", "salary_is_predicted"], dropna=False, sort=True
    ) if not salaries.empty else []:
        lower_values = pd.to_numeric(group["salary_min"], errors="coerce").dropna().to_numpy(dtype=float)
        upper_values = pd.to_numeric(group["salary_max"], errors="coerce").dropna().to_numpy(dtype=float)
        minimums = pd.to_numeric(group["salary_min"], errors="coerce").to_numpy(dtype=float)
        maximums = pd.to_numeric(group["salary_max"], errors="coerce").to_numpy(dtype=float)
        representative: list[float] = []
        for low, high in zip(minimums, maximums, strict=True):
            if np.isfinite(low) and np.isfinite(high):
                representative.append(float((low + high) / 2))
            elif np.isfinite(low):
                representative.append(float(low))
            elif np.isfinite(high):
                representative.append(float(high))
        values = np.asarray(representative, dtype=float)
        groups.append(
            SalaryBand(
                currency=str(currency) if pd.notna(currency) else "Unspecified",
                salary_period=str(period) if pd.notna(period) else "Unspecified",
                is_predicted=bool(predicted) if pd.notna(predicted) else None,
                sample_count=len(group),
                reported_min=float(np.min(lower_values)) if lower_values.size else None,
                median_representative_salary=float(np.median(values)) if values.size else None,
                reported_max=float(np.max(upper_values)) if upper_values.size else None,
                representative_salary_q1=float(np.percentile(values, 25)) if values.size else None,
                representative_salary_q3=float(np.percentile(values, 75)) if values.size else None,
            )
        )
    salary_count = len(salaries)
    # The headline is one comparable sample. Keep estimates and unknown
    # provenance in the detailed bands, never in the reported average.
    verified = salaries.dropna(subset=["salary_currency", "salary_period"]).copy()
    if not verified.empty:
        verified = verified.loc[
            verified["salary_is_predicted"].eq(False)
            & verified["salary_currency"].str.strip().ne("")
            & verified["salary_period"].str.strip().ne("")
        ]
    verified_summary = None
    if not verified.empty:
        verified = max(
            verified.groupby(["salary_currency", "salary_period"], sort=True),
            key=lambda pair: len(pair[1]),
        )[1]
        valid_values = []
        for _, row in verified.iterrows():
            low = float(row["salary_min"]) if pd.notna(row["salary_min"] ) else None
            high = float(row["salary_max"]) if pd.notna(row["salary_max"]) else None
            if low is not None and high is not None:
                valid_values.append((low + high) / 2)
            elif low is not None:
                valid_values.append(low)
            elif high is not None:
                valid_values.append(high)
        if valid_values:
            verified_summary = VerifiedSalarySummary(
                valid_salary_records=len(valid_values),
                median_salary=float(np.median(valid_values)),
                average_salary=sum(valid_values) / len(valid_values),
                minimum_salary=min(valid_values),
                maximum_salary=max(valid_values),
                currency=verified.iloc[0]["salary_currency"],
                salary_period=verified.iloc[0]["salary_period"],
            )
    return SalaryAnalysisResponse(
        metadata=_metadata(frame, filters, undated_count),
        jobs_with_salary=salary_count,
        missing_salary_count=len(frame) - salary_count,
        groups=groups,
        verified_summary=verified_summary,
        methodology=(
            "Salary groups are separated by reported currency, period, and predicted flag; no currency conversion is applied. "
            "For median and quartiles, each job contributes the midpoint when both bounds exist, otherwise its single reported bound."
        ),
    )


def job_trends(
    session: Session,
    filters: AnalyticsFilters,
    *,
    interval: Literal["daily", "weekly", "monthly"] = "monthly",
    include_sources: bool = False,
) -> JobTrendResponse:
    frame, _, undated_count = _load_scope(session, filters)
    excluded = frame["source"].isin(UNDATED_SOURCES)
    frame = frame.loc[~excluded]
    dated = frame.loc[frame["posted_at"].notna()].copy()
    breakdown: list[PeriodSummary] = []
    sources: list[SourceTrend] = []
    if not dated.empty:
        frequency = {"daily": "D", "weekly": "W-SUN", "monthly": "M"}[interval]
        dated["period"] = dated["posted_at"].dt.tz_localize(None).dt.to_period(frequency).astype(str)
        skills_by_job = {}
        for job_id, skill_id in session.execute(
            select(JobSkill.job_id, JobSkill.skill_id).where(JobSkill.job_id.in_(dated["id"].tolist()))
        ):
            skills_by_job.setdefault(job_id, set()).add(skill_id)

        def summarize(rows: pd.DataFrame) -> list[PeriodSummary]:
            # Count distinct companies and skills across feeds, even when a job has several skills.
            return [
                PeriodSummary(
                    period=period, count=len(group), companies=group["company_id"].nunique(),
                    locations=group["location"].nunique(),
                    skills=len({skill for job in group["id"] for skill in skills_by_job.get(job, ())}),
                )
                for period, group in rows.groupby("period")
            ]

        breakdown = summarize(dated)
        if include_sources:
            for source, jobs in dated.groupby("source"):
                daily = jobs.groupby(jobs["posted_at"].dt.date).size()
                sources.append(SourceTrend(
                    source=source, dated_count=len(jobs), peak_date=daily.idxmax(),
                    peak_count=int(daily.max()), breakdown=summarize(jobs),
                ))
    return JobTrendResponse(
        metadata=_metadata(frame, filters, undated_count),
        interval=interval,
        excluded_dates=int(excluded.sum()),
        undated_job_count=undated_count,
        series=[TrendPoint(period=row.period, count=row.count) for row in breakdown],
        breakdown=breakdown,
        sources=sources,
    )


def emerging_skills(
    session: Session,
    filters: AnalyticsFilters,
    *,
    minimum_skill_sample_size: int = 5,
    limit: int = 20,
) -> EmergingSkillsResponse:
    end_date = min(filters.end_date or datetime.now(UTC).date(), datetime.now(UTC).date() - timedelta(days=1))
    if filters.start_date:
        range_start = filters.start_date
        total_days = (end_date - range_start).days + 1
        if total_days < 2:
            raise ValueError("Emerging skill analysis requires a range spanning at least two days")
        window_days = max(1, total_days // 2)
        current_end = end_date
        current_start = current_end - timedelta(days=window_days - 1)
        previous_end = current_start - timedelta(days=1)
        previous_start = previous_end - timedelta(days=window_days - 1)
    else:
        window_days = 30
        current_end = end_date
        current_start = current_end - timedelta(days=window_days - 1)
        previous_end = current_start - timedelta(days=1)
        previous_start = previous_end - timedelta(days=window_days - 1)
    emerging_filters = AnalyticsFilters(
        location=filters.location,
        country=filters.country,
        role=filters.role,
        experience_level=filters.experience_level,
        start_date=previous_start,
        end_date=current_end,
    )
    frame, _, undated_count = _load_scope(session, emerging_filters)
    ids = _scope_job_ids(frame)
    previous_mask = frame["posted_at"].dt.date.between(previous_start, previous_end) if ids else pd.Series(dtype=bool)
    current_mask = frame["posted_at"].dt.date.between(current_start, current_end) if ids else pd.Series(dtype=bool)
    previous_ids = frame.loc[previous_mask, "id"].tolist() if ids else []
    current_ids = frame.loc[current_mask, "id"].tolist() if ids else []
    previous_sample = len(previous_ids)
    current_sample = len(current_ids)
    previous_skill_sample = int(
        session.scalar(
            select(func.count(distinct(JobSkill.job_id))).where(JobSkill.job_id.in_(previous_ids))
        )
        or 0
    ) if previous_ids else 0
    current_skill_sample = int(
        session.scalar(
            select(func.count(distinct(JobSkill.job_id))).where(JobSkill.job_id.in_(current_ids))
        )
        or 0
    ) if current_ids else 0
    results: list[EmergingSkillItem] = []
    status: Literal["ok", "insufficient_history"] = "insufficient_history"

    if (
        coverage(panel_days(session, previous_start, current_end), previous_start, current_end)
        and previous_skill_sample >= minimum_skill_sample_size
        and current_skill_sample >= minimum_skill_sample_size
    ):
        previous_counts = {
            name: (category, int(count))
            for name, category, count in session.execute(
                select(Skill.canonical_name, Skill.category, func.count(distinct(JobSkill.job_id)))
                .join(JobSkill, JobSkill.skill_id == Skill.id)
                .where(JobSkill.job_id.in_(previous_ids))
                .group_by(Skill.id, Skill.canonical_name, Skill.category)
            ).all()
        }
        current_rows = session.execute(
            select(Skill.canonical_name, Skill.category, func.count(distinct(JobSkill.job_id)).label("count"))
            .join(JobSkill, JobSkill.skill_id == Skill.id)
            .where(JobSkill.job_id.in_(current_ids))
            .group_by(Skill.id, Skill.canonical_name, Skill.category)
            .order_by(func.count(distinct(JobSkill.job_id)).desc(), Skill.canonical_name)
        ).all()
        for name, category, current_count in current_rows:
            old_count = previous_counts.get(name, (category, 0))[1]
            change = int(current_count) - int(old_count)
            delta = int(current_count) / current_sample - int(old_count) / previous_sample
            if delta <= 0:
                continue
            results.append(
                EmergingSkillItem(
                    skill=name,
                    category=category,
                    previous_job_count=int(old_count),
                    current_job_count=int(current_count),
                    share_change_pp=round(100 * delta, 3),
                    change_count=change,
                    change_percent=round(change * 100 / int(old_count), 2) if old_count else None,
                    label="increased" if old_count else "newly_observed",
                )
            )
        results = sorted(results, key=lambda item: (-item.share_change_pp, -item.current_job_count, item.skill))[:limit]
        status = "ok"

    return EmergingSkillsResponse(
        metadata=_metadata(frame, emerging_filters, undated_count),
        status=status,
        previous_period_start=previous_start,
        previous_period_end=previous_end,
        current_period_start=current_start,
        current_period_end=current_end,
        previous_sample_size=previous_sample,
        current_sample_size=current_sample,
        previous_skill_sample_size=previous_skill_sample,
        current_skill_sample_size=current_skill_sample,
        minimum_skill_sample_size=minimum_skill_sample_size,
        distribution=results,
    )

def data_source_stats(session: Session) -> DataSourceStatsResponse:
    from app.models import Job, JobSkill

    provider_rows = session.execute(
        select(Job.source, func.count(Job.id), func.count(distinct(Job.dedupe_hash)), func.max(Job.last_seen_at))
        .where(Job.source != "demo")
        .group_by(Job.source)
        .order_by(Job.source)
    ).all()

    providers = []
    total_collected = 0
    unique_jobs = int(session.scalar(select(func.count(distinct(Job.dedupe_hash))).where(Job.source != "demo")) or 0)
    usable_descriptions = int(session.scalar(select(func.count(Job.id)).where(Job.source != "demo", Job.description.is_not(None), Job.description_is_snippet.is_(False))) or 0)
    jobs_with_skills = int(session.scalar(select(func.count(distinct(JobSkill.job_id))).select_from(JobSkill).join(Job, Job.id == JobSkill.job_id).where(Job.source != "demo")) or 0)

    for source, collected, source_unique, last_sync in provider_rows:
        source_usable = int(session.scalar(select(func.count(Job.id)).where(Job.source == source, Job.description.is_not(None), Job.description_is_snippet.is_(False))) or 0)
        source_skill_jobs = int(session.scalar(select(func.count(distinct(JobSkill.job_id))).select_from(JobSkill).join(Job, Job.id == JobSkill.job_id).where(Job.source == source)) or 0)
        total_collected += int(collected)
        providers.append(ProviderSourceStat(
            provider=str(source),
            collected_jobs=int(collected),
            unique_jobs=int(source_unique),
            usable_descriptions=source_usable,
            extracted_skill_jobs=source_skill_jobs,
            last_successful_sync=last_sync,
        ))

    last_sync = session.scalar(select(func.max(Job.last_seen_at)).where(Job.source != "demo"))
    refresh_status = "no_live_sources"
    if last_sync:
        if last_sync.tzinfo is None:
            last_sync = last_sync.replace(tzinfo=UTC)
        refresh_status = "recent" if datetime.now(UTC) - last_sync <= timedelta(days=1) else "historical"
    settings = get_settings()
    latest = session.scalar(select(func.max(FeedCheck.day)))
    checks = {}
    if latest:
        for c in session.scalars(select(FeedCheck).where(FeedCheck.day == latest).order_by(FeedCheck.source)):
            group = checks.setdefault(c.source, dict(source=c.source, checked_at=c.checked_at,
                                      checked_boards=0, failures=[], sampled=c.status == "sample"))
            group["checked_boards"] += 1
            if c.status in ("failed", "partial"):
                group["failures"].append(f"{c.board} ({c.reason or c.status})")
    state = availability().label("state")
    return DataSourceStatsResponse(
        checks=list(checks.values()),
        status_counts=dict(session.execute(select(state, func.count(Job.id)).where(
            Job.source != "demo").group_by("state")).all()),
        indexed_jobs=session.scalar(select(func.count(JobEmbedding.job_id))),
        live_search="jsearch" if settings.jsearch_api_enabled and settings.jsearch_api_key and settings.jsearch_daily_budget else None,
        providers=providers,
        total_collected_jobs=total_collected,
        unique_jobs=unique_jobs,
        usable_descriptions=usable_descriptions,
        jobs_with_extracted_skills=jobs_with_skills,
        last_successful_sync=last_sync,
        refresh_status=refresh_status,
    )


def salary_comparison(session, filters, dimension):
    frame, _, _ = _load_scope(session, filters, classify=dimension == "experience")
    reported = frame.loc[(frame.salary_currency == "INR") & (frame.salary_period == "year")
                         & (frame.salary_is_predicted == False)].copy()
    if reported.empty:
        return []
    reported["pay"] = reported[["salary_min", "salary_max"]].apply(pd.to_numeric, errors="coerce").mean(axis=1)
    reported = reported.loc[reported.pay > 0]
    if dimension == "skill":
        rows = session.execute(select(JobSkill.job_id, Skill.canonical_name)
                               .join(Skill, Skill.id == JobSkill.skill_id)
                               .where(JobSkill.job_id.in_(reported.id.tolist()),
                                      Skill.category.in_(TECHNICAL_CATEGORIES))).all()
        if not rows:
            return []
        reported = reported.merge(pd.DataFrame(rows, columns=["id", "skill"]), on="id")
    column = {"role": "title", "experience": "experience_level", "location": "location",
              "company": "company_name", "skill": "skill"}[dimension]
    groups = reported.groupby(column).pay.agg(["size", "median"]).sort_values("size", ascending=False, kind="stable")
    return [dict(label=_LEVEL_LABELS.get(label, label) if dimension == "experience" else label,
                 listings=int(row["size"]), median=float(row["median"])) for label, row in groups.iterrows()]

from datetime import UTC, date, datetime
from uuid import UUID, uuid4

import pandas as pd
from sqlalchemy import and_, select
from app.services.evidence import UNDATED_SOURCES, panel_days, coverage
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import ApplicationError
from app.forecasting.engine import (
    DemandObservation,
    ForecastResult,
    Frequency,
    forecast_from_history,
)
from app.services.markets import canonical_city, market_conditions
from app.models import Job, JobSkill, Skill, SkillDemandForecast


def _get_skill(session: Session, skill_id: UUID) -> Skill:
    skill = session.get(Skill, skill_id)
    if skill is None:
        raise ApplicationError(404, "skill_not_found", "Skill was not found")
    return skill


def build_historical_demand(
    session: Session,
    skill_id: UUID,
    *,
    frequency: Frequency,
    role: str | None = None,
    location: str | None = None,
) -> list[DemandObservation]:
    conditions = [Job.source != "demo", Job.source.not_in(UNDATED_SOURCES),
                  Job.posted_at.is_not(None), Job.posted_at <= datetime.now(UTC)]
    if role:
        conditions.append(Job.title.icontains(role.strip(), autoescape=True))
    if location:
        conditions.extend(market_conditions(location))
    rows = session.execute(
        select(Job.posted_at, JobSkill.job_id).select_from(Job)
        .outerjoin(JobSkill, and_(JobSkill.job_id == Job.id, JobSkill.skill_id == skill_id))
        .where(*conditions).order_by(Job.posted_at)
    ).all()
    if not rows:
        return []
    freq = "M" if frequency == "monthly" else "W-SUN"
    dates = pd.to_datetime([p for p, _ in rows], utc=True).tz_localize(None).to_period(freq)
    counts = pd.Series([int(j is not None) for _, j in rows], index=dates).groupby(level=0).agg(["sum", "size"])
    panels = panel_days(session, dates[0].start_time.date(), dates[-1].end_time.date())
    return [
        DemandObservation(period.start_time.date(), int(row["sum"]), int(row["size"]),
                          coverage(panels, period.start_time.date(), period.end_time.date()))
        for period, row in counts.iterrows()
    ]


def training_window(observations, frequency):
    """Use the latest uninterrupted closed periods with comparable daily coverage."""
    freq = "M" if frequency == "monthly" else "W-SUN"
    expected = pd.Period(datetime.now(UTC).date(), freq=freq) - 1
    result = []
    for point in reversed(observations):
        period = pd.Period(point.period, freq=freq)
        if period > expected:
            continue
        if (period != expected or point.listings < 20 or not point.coverage
                or (result and point.coverage != result[-1].coverage)):
            break
        result.append(point)
        expected -= 1
    return list(reversed(result))


def evaluate_skill_forecast(
    session: Session,
    skill_id: UUID,
    *,
    frequency: Frequency,
    horizon: int,
    role: str | None = None,
    location: str | None = None,
    settings: Settings | None = None,
) -> tuple[Skill, list[DemandObservation], ForecastResult]:
    settings = settings or get_settings()
    skill = _get_skill(session, skill_id)
    minimum = (
        settings.forecast_min_monthly_observations
        if frequency == "monthly"
        else settings.forecast_min_weekly_observations
    )
    if horizon > settings.forecast_max_horizon:
        raise ApplicationError(
            422,
            "forecast_horizon_too_large",
            f"Forecast horizon cannot exceed {settings.forecast_max_horizon} {frequency} periods",
        )
    observations = build_historical_demand(
        session,
        skill_id,
        frequency=frequency,
        role=role,
        location=location,
    )
    window = training_window(observations, frequency)
    result = forecast_from_history(
        window if sum(p.count for p in window) >= 10 else [],
        frequency=frequency,
        horizon=horizon,
        minimum_observations=minimum,
    )
    return skill, observations, result


def _upsert(table, dialect: str):
    if dialect == "postgresql":
        return pg_insert(table)
    if dialect == "sqlite":
        return sqlite_insert(table)
    raise RuntimeError(f"Forecast storage is not configured for dialect: {dialect}")


def persist_forecasts(
    session: Session,
    skill: Skill,
    result: ForecastResult,
    *,
    role: str | None = None,
    location: str | None = None,
) -> None:
    if result.status == "insufficient_history" or not result.forecasts:
        return
    dialect = session.get_bind().dialect.name
    region_code = (canonical_city(location) or "global").strip()[:80] or "global"
    job_family = (role or "all").strip()[:120] or "all"
    metrics = result.to_metrics_json()
    metrics["run_id"] = str(uuid4())
    generated_at = datetime.now(UTC)
    for point in result.forecasts:
        statement = _upsert(SkillDemandForecast, dialect).values(
            skill_id=skill.id,
            target_period=point.period,
            frequency=result.frequency,
            region_code=region_code,
            job_family=job_family,
            model_name=result.selected_model or "last_value_baseline",
            model_version=result.selected_model_version or "1",
            predicted_demand=point.predicted_demand,
            lower_bound=point.lower_bound,
            upper_bound=point.upper_bound,
            training_observations=result.training_observations,
            training_through=result.training_through,
            validation_metrics=metrics,
            generated_at=generated_at,
        )
        statement = statement.on_conflict_do_update(
            index_elements=[
                "skill_id", "target_period", "frequency", "region_code", "job_family", "model_version"
            ],
            set_={
                "model_name": statement.excluded.model_name,
                "predicted_demand": statement.excluded.predicted_demand,
                "lower_bound": statement.excluded.lower_bound,
                "upper_bound": statement.excluded.upper_bound,
                "training_observations": statement.excluded.training_observations,
                "training_through": statement.excluded.training_through,
                "validation_metrics": statement.excluded.validation_metrics,
                "generated_at": statement.excluded.generated_at,
            },
        )
        session.execute(statement)
    session.commit()


def get_stored_forecasts(
    session: Session,
    skill_id: UUID,
    *,
    frequency: Frequency,
    role: str | None = None,
    location: str | None = None,
) -> tuple[Skill, list[DemandObservation], list[SkillDemandForecast]]:
    skill = _get_skill(session, skill_id)
    observations = build_historical_demand(
        session,
        skill_id,
        frequency=frequency,
        role=role,
        location=location,
    )
    region_code = (canonical_city(location) or "global").strip()[:80] or "global"
    job_family = (role or "all").strip()[:120] or "all"
    rows = session.scalars(
        select(SkillDemandForecast)
        .where(
            SkillDemandForecast.skill_id == skill_id,
            SkillDemandForecast.frequency == frequency,
            SkillDemandForecast.region_code == region_code,
            SkillDemandForecast.job_family == job_family,
        )
        .order_by(SkillDemandForecast.generated_at.desc(), SkillDemandForecast.target_period.asc())
    ).all()
    # The horizon can shrink between training runs. Never splice an old tail
    # onto a new run, even if both runs used the same model and cutoff.
    if not rows:
        return skill, observations, []
    latest = rows[0]
    run_id = (latest.validation_metrics or {}).get("run_id")
    latest_by_period: dict[date, SkillDemandForecast] = {}
    for row in rows:
        if run_id:
            if (row.validation_metrics or {}).get("run_id") != run_id:
                continue
        elif (row.training_through, row.model_name, row.model_version) != (
            latest.training_through, latest.model_name, latest.model_version
        ):
            continue
        latest_by_period.setdefault(row.target_period, row)
    forecasts = sorted(latest_by_period.values(), key=lambda row: row.target_period)
    return skill, observations, forecasts


def get_publishable_forecasts(session, skill_id, *, frequency, role=None, location=None):
    skill, history, rows = get_stored_forecasts(
        session, skill_id, frequency=frequency, role=role, location=location
    )
    if len(role or "") > 120 or len(location or "") > 80:
        return skill, history, []
    if rows:
        window = training_window(history, frequency)
        config = get_settings()
        required = (config.forecast_min_monthly_observations if frequency == "monthly"
                    else config.forecast_min_weekly_observations)
        if (len(window) < required or sum(p.count for p in window) < 10
                or rows[0].training_through != window[-1].period
                or (rows[0].validation_metrics or {}).get("history_version") != 2):
            rows = []
    return skill, history, rows

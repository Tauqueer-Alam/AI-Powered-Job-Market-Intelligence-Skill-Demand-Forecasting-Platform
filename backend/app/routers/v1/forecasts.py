from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.forecasting.engine import history_is_contiguous
from app.models import User
from app.routers.deps import get_current_user
from app.schemas.forecasting import (
    ForecastFrequency,
    ForecastTrainingResponse,
    HistoricalDemandPoint,
    ModelScore,
    ForecastMetric,
    PredictedDemandPoint,
    StoredForecastResponse,
)
from app.services.forecasting import (
    evaluate_skill_forecast,
    get_stored_forecasts,
    persist_forecasts,
)

router = APIRouter(tags=["forecasting"])


def _score(evaluation) -> ModelScore | None:
    if evaluation is None:
        return None
    return ModelScore(
        model_name=evaluation.model_name,
        validation=ForecastMetric(mae=evaluation.validation.mae, rmse=evaluation.validation.rmse),
        test=ForecastMetric(mae=evaluation.test.mae, rmse=evaluation.test.rmse),
        available=evaluation.available,
        error=evaluation.error,
    )


def _required_observations(settings: Settings, frequency: ForecastFrequency) -> int:
    return (
        settings.forecast_min_monthly_observations
        if frequency == "monthly"
        else settings.forecast_min_weekly_observations
    )


@router.post("/skills/{skill_id}/train", response_model=ForecastTrainingResponse)
def train_skill_forecast(
    skill_id: UUID,
    frequency: ForecastFrequency = Query(default="monthly"),
    horizon: int = Query(default=3, ge=1, le=52),
    role: str | None = Query(default=None, max_length=100),
    location: str | None = Query(default=None, max_length=80),
    session: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ForecastTrainingResponse:
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Forecast training requires administrator access")
    settings = get_settings()
    skill, observations, result = evaluate_skill_forecast(
        session,
        skill_id,
        frequency=frequency,
        horizon=horizon,
        role=role,
        location=location,
        settings=settings,
    )
    persist_forecasts(session, skill, result, role=role, location=location)
    return ForecastTrainingResponse(
        skill_id=skill.id,
        skill=skill.canonical_name,
        status=result.status,
        frequency=result.frequency,
        horizon=horizon,
        observations=result.observations,
        required_observations=result.required_observations,
        observed_start=result.observed_start,
        observed_end=result.observed_end,
        training_observations=result.training_observations,
        training_through=result.training_through,
        selected_model=result.selected_model,
        selected_model_version=result.selected_model_version,
        baseline_evaluation=_score(result.baseline_evaluation),
        candidate_evaluations=[_score(item) for item in result.candidate_evaluations],
        selected_test_metrics=(
            ForecastMetric(
                mae=result.selected_test_metrics.mae,
                rmse=result.selected_test_metrics.rmse,
            )
            if result.selected_test_metrics
            else None
        ),
        model_improved_over_baseline=result.model_improved_over_baseline,
        historical=[HistoricalDemandPoint(period=item.period, observed_job_count=item.count) for item in observations],
        forecast=[
            PredictedDemandPoint(period=item.period, predicted_job_count=item.predicted_demand)
            for item in result.forecasts
        ],
        guaranteed_outcome=False,
        limitation=result.limitation,
    )


@router.get("/skills/{skill_id}", response_model=StoredForecastResponse)
def read_skill_forecast(
    skill_id: UUID,
    frequency: ForecastFrequency = Query(default="monthly"),
    role: str | None = Query(default=None, max_length=100),
    location: str | None = Query(default=None, max_length=80),
    session: Session = Depends(get_db),
) -> StoredForecastResponse:
    skill, observations, forecasts = get_stored_forecasts(
        session,
        skill_id,
        frequency=frequency,
        role=role,
        location=location,
    )
    settings = get_settings()
    required = _required_observations(settings, frequency)
    if forecasts:
        latest = forecasts[-1]
        status = (latest.validation_metrics or {}).get("status", "forecasted")
        if status not in {"forecasted", "no_model_improvement", "insufficient_history"}:
            status = "forecasted"
        model_name = latest.model_name
        model_version = latest.model_version
        training_observations = latest.training_observations
        training_through = latest.training_through
        validation_metrics = latest.validation_metrics
        generated_at = latest.generated_at
        limitation = (
            "Predictions are estimates from persisted, non-demo job-skill records and are not guaranteed outcomes. "
            "Historical observations and forecasts are returned separately."
        )
    else:
        model_name = None
        model_version = None
        training_observations = None
        training_through = None
        validation_metrics = None
        generated_at = None
        status = "insufficient_history" if (
            len(observations) < required or not history_is_contiguous(observations, frequency)
        ) else "not_trained"
        limitation = (
            "More consecutive observations are needed before training. Missing periods stay blank."
            if status == "insufficient_history" else
            "The series meets the history requirement. An administrator can train a forecast."
        )

    return StoredForecastResponse(
        observations=len(observations),
        skill_id=skill.id,
        skill=skill.canonical_name,
        frequency=frequency,
        historical=[HistoricalDemandPoint(period=item.period, observed_job_count=item.count) for item in observations],
        forecast=[
            PredictedDemandPoint(period=row.target_period, predicted_job_count=row.predicted_demand)
            for row in forecasts
        ],
        selected_model=model_name,
        model_version=model_version,
        training_observations=training_observations,
        training_through=training_through,
        validation_metrics=validation_metrics,
        generated_at=generated_at,
        status=status,
        required_observations=required,
        limitation=limitation,
    )

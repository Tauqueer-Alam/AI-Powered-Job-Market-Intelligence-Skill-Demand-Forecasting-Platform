from datetime import date
from uuid import uuid4

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.forecasting.engine import ForecastPoint, ForecastResult, ModelEvaluation, ModelMetrics
from app.models import Skill, SkillDemandForecast
from app.services.forecasting import persist_forecasts


def test_forecast_records_store_frequency_horizon_and_model_metrics() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    baseline = ModelEvaluation(
        model_name="last_value_baseline",
        validation=ModelMetrics(mae=2.0, rmse=2.2),
        test=ModelMetrics(mae=2.1, rmse=2.3),
        available=True,
    )
    result = ForecastResult(
        status="forecasted",
        frequency="monthly",
        observations=30,
        required_observations=24,
        observed_start=date(2024, 1, 1),
        observed_end=date(2026, 6, 1),
        training_observations=30,
        training_through=date(2026, 6, 1),
        selected_model="last_value_baseline",
        selected_model_version="1",
        baseline_evaluation=baseline,
        candidate_evaluations=(),
        selected_test_metrics=baseline.test,
        model_improved_over_baseline=False,
        forecasts=(
            ForecastPoint(date(2026, 7, 1), 8),
            ForecastPoint(date(2026, 8, 1), 9),
        ),
        limitation="Test-only forecast result.",
    )

    with Session(engine) as session:
        skill = Skill(canonical_name="Python", slug="python", category="Programming Languages", aliases=[])
        session.add(skill)
        session.flush()
        persist_forecasts(session, skill, result, role="Data Engineer", location="Toronto")
        stored = list(session.scalars(select(SkillDemandForecast).order_by(SkillDemandForecast.target_period)))

        assert len(stored) == 2
        assert stored[0].frequency == "monthly"
        assert stored[0].predicted_demand == 8
        assert stored[0].training_observations == 30
        assert stored[0].training_through == date(2026, 6, 1)
        assert stored[0].validation_metrics["baseline"]["model_name"] == "last_value_baseline"
        assert stored[0].region_code == "Toronto"
        assert stored[0].job_family == "Data Engineer"

        persist_forecasts(session, skill, result, role="Data Engineer", location="Toronto")
        stored_again = list(session.scalars(select(SkillDemandForecast)))
        assert len(stored_again) == 2

    engine.dispose()


def test_insufficient_result_is_never_persisted() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    result = ForecastResult(
        status="insufficient_history",
        frequency="weekly",
        observations=3,
        required_observations=52,
        observed_start=date(2026, 1, 5),
        observed_end=date(2026, 1, 19),
        training_observations=0,
        training_through=None,
        selected_model=None,
        selected_model_version=None,
        baseline_evaluation=None,
        candidate_evaluations=(),
        selected_test_metrics=None,
        model_improved_over_baseline=False,
        forecasts=(),
        limitation="Insufficient history.",
    )

    with Session(engine) as session:
        skill = Skill(canonical_name="Python", slug="python", category="Programming Languages", aliases=[])
        session.add(skill)
        session.flush()
        persist_forecasts(session, skill, result)
        assert list(session.scalars(select(SkillDemandForecast))) == []

    engine.dispose()

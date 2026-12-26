from datetime import date
import math

import numpy as np
import pandas as pd

from app.forecasting.engine import (
    DemandObservation,
    evaluate_forecasters,
    forecast_from_history,
)


def monthly_observations(length: int = 72) -> list[DemandObservation]:
    periods = pd.date_range("2018-01-01", periods=length, freq="MS")
    return [
        DemandObservation(
            period=period.date(),
            count=max(1, int(round(25 + index * 1.8 + 5 * math.sin(index * 2 * math.pi / 12)))),
        )
        for index, period in enumerate(periods)
    ]


def test_short_or_gapped_history_returns_no_predictions() -> None:
    short = monthly_observations(10)
    short_result = forecast_from_history(short, frequency="monthly", horizon=3)
    assert short_result.status == "insufficient_history"
    assert short_result.forecasts == ()
    assert short_result.required_observations == 24

    full = monthly_observations(30)
    missing_period = full[:12] + full[13:]
    gap_result = forecast_from_history(missing_period, frequency="monthly", horizon=3)
    assert gap_result.status == "insufficient_history"
    assert gap_result.forecasts == ()
    assert "missing periods" in gap_result.limitation


def test_chronological_evaluation_compares_baseline_prophet_and_xgboost() -> None:
    observations = monthly_observations()
    baseline, candidates, splits = evaluate_forecasters(
        observations,
        frequency="monthly",
    )

    assert baseline is not None
    assert baseline.model_name == "last_value_baseline"
    assert splits is not None
    train_size, validation_size, test_size = splits
    assert train_size + validation_size + test_size == len(observations)
    assert observations[train_size - 1].period < observations[train_size].period
    assert observations[train_size + validation_size - 1].period < observations[-test_size].period
    assert {candidate.model_name for candidate in candidates} == {"prophet", "xgboost_lag"}
    assert all(candidate.available for candidate in candidates)
    assert all(candidate.validation.mae is not None for candidate in candidates if candidate.available)
    assert all(candidate.test.rmse is not None for candidate in candidates if candidate.available)


def test_forecast_is_separate_from_observed_history_and_not_guaranteed() -> None:
    observations = monthly_observations()
    result = forecast_from_history(observations, frequency="monthly", horizon=4)

    assert result.status in {"forecasted", "no_model_improvement"}
    assert result.observations == 72
    assert result.training_observations == 72
    assert result.training_through == observations[-1].period
    assert len(result.forecasts) == 4
    assert all(0 <= p.lower_bound <= p.predicted_demand <= p.upper_bound for p in result.forecasts)
    assert result.to_metrics_json()["backtest"] == "expanding_window"
    assert result.forecasts[0].period > observations[-1].period
    assert all(point.predicted_demand >= 0 for point in result.forecasts)
    assert "not a guaranteed" in result.limitation
    if result.model_improved_over_baseline:
        candidate = next(item for item in result.candidate_evaluations if item.model_name == result.selected_model)
        baseline = result.baseline_evaluation
        assert baseline is not None
        assert candidate.validation.mae < baseline.validation.mae
        assert candidate.validation.rmse < baseline.validation.rmse
        assert candidate.test.mae < baseline.test.mae
        assert candidate.test.rmse < baseline.test.rmse


def test_weekly_minimum_observation_gate() -> None:
    periods = pd.date_range("2025-01-06", periods=20, freq="W-MON")
    observations = [DemandObservation(period=period.date(), count=1 + (index % 4)) for index, period in enumerate(periods)]
    result = forecast_from_history(observations, frequency="weekly", horizon=2)

    assert result.status == "insufficient_history"
    assert result.required_observations == 52

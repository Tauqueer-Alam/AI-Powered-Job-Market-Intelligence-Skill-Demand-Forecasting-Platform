from dataclasses import asdict, dataclass
from datetime import date
import math
from typing import Literal, Protocol

import numpy as np
import pandas as pd

Frequency = Literal["weekly", "monthly"]


@dataclass(frozen=True, slots=True)
class DemandObservation:
    period: date
    count: int
    listings: int = 0
    coverage: str | None = None


@dataclass(frozen=True, slots=True)
class ModelMetrics:
    mae: float | None
    rmse: float | None


@dataclass(frozen=True, slots=True)
class ModelEvaluation:
    model_name: str
    validation: ModelMetrics
    test: ModelMetrics
    available: bool
    error: str | None = None


@dataclass(frozen=True, slots=True)
class ForecastPoint:
    period: date
    predicted_demand: int
    lower_bound: int | None = None
    upper_bound: int | None = None


@dataclass(frozen=True, slots=True)
class ForecastResult:
    status: Literal["forecasted", "insufficient_history", "no_model_improvement"]
    frequency: Frequency
    observations: int
    required_observations: int
    observed_start: date | None
    observed_end: date | None
    training_observations: int
    training_through: date | None
    selected_model: str | None
    selected_model_version: str | None
    baseline_evaluation: ModelEvaluation | None
    candidate_evaluations: tuple[ModelEvaluation, ...]
    selected_test_metrics: ModelMetrics | None
    model_improved_over_baseline: bool
    forecasts: tuple[ForecastPoint, ...]
    limitation: str

    def to_metrics_json(self) -> dict[str, object]:
        return {
            "frequency": self.frequency,
            "backtest": "expanding_window",
            "interval": "80% empirical absolute error by horizon",
            "history_version": 2,
            "status": self.status,
            "required_observations": self.required_observations,
            "observations": self.observations,
            "observed_start": self.observed_start.isoformat() if self.observed_start else None,
            "observed_end": self.observed_end.isoformat() if self.observed_end else None,
            "model_improved_over_baseline": self.model_improved_over_baseline,
            "baseline": asdict(self.baseline_evaluation) if self.baseline_evaluation else None,
            "candidates": [asdict(item) for item in self.candidate_evaluations],
            "selected_test_metrics": asdict(self.selected_test_metrics) if self.selected_test_metrics else None,
        }


class Forecaster(Protocol):
    name: str
    version: str

    def predict(
        self,
        history: np.ndarray,
        horizon: int,
        frequency: Frequency,
        history_start: date,
    ) -> np.ndarray: ...


class LastValueForecaster:
    name = "last_value_baseline"
    version = "1"

    def predict(self, history: np.ndarray, horizon: int, frequency: Frequency, history_start: date) -> np.ndarray:
        if history.size == 0:
            raise ValueError("history cannot be empty")
        return np.full(horizon, max(0.0, float(history[-1])), dtype=float)


class XGBoostLagForecaster:
    name = "xgboost_lag"
    version = "1"

    def predict(self, history: np.ndarray, horizon: int, frequency: Frequency, history_start: date) -> np.ndarray:
        from xgboost import XGBRegressor

        history = np.asarray(history, dtype=float)
        if len(history) < 8:
            raise ValueError("XGBoost lag model needs at least 8 training observations")
        lags = 3
        features = []
        targets = []
        for index in range(lags, len(history)):
            features.append(self._features(history[:index], index, frequency))
            targets.append(history[index])
        model = XGBRegressor(
            objective="reg:squarederror",
            n_estimators=100,
            max_depth=2,
            learning_rate=0.04,
            subsample=1.0,
            colsample_bytree=1.0,
            reg_lambda=2.0,
            random_state=17,
            n_jobs=1,
            verbosity=0,
        )
        model.fit(np.asarray(features), np.asarray(targets))
        rolling = history.tolist()
        predictions = []
        for step in range(horizon):
            prediction = max(0.0, float(model.predict(np.asarray([self._features(np.asarray(rolling), len(rolling), frequency)]))[0]))
            predictions.append(prediction)
            rolling.append(prediction)
        return np.asarray(predictions, dtype=float)

    @staticmethod
    def _features(history: np.ndarray, index: int, frequency: Frequency) -> list[float]:
        last = history[-3:][::-1]
        if len(last) < 3:
            raise ValueError("at least three lag values are required")
        cycle = 12 if frequency == "monthly" else 52
        phase = (index % cycle) / cycle
        return [float(last[0]), float(last[1]), float(last[2]), float(np.mean(last)), phase]


class ProphetForecaster:
    name = "prophet"
    version = "1"

    def predict(self, history: np.ndarray, horizon: int, frequency: Frequency, history_start: date) -> np.ndarray:
        from prophet import Prophet

        history = np.asarray(history, dtype=float)
        if len(history) < 12:
            raise ValueError("Prophet candidate needs at least 12 training observations")
        dates = _period_dates(len(history), frequency, start=history_start)
        frame = pd.DataFrame({"ds": pd.to_datetime(dates), "y": history})
        model = Prophet(
            yearly_seasonality=(frequency == "monthly" and len(history) >= 24),
            weekly_seasonality=False,
            daily_seasonality=False,
            uncertainty_samples=0,
        )
        model.fit(frame)
        future = model.make_future_dataframe(
            periods=horizon,
            freq="MS" if frequency == "monthly" else "W-MON",
            include_history=False,
        )
        prediction = model.predict(future)["yhat"].to_numpy(dtype=float)
        return np.maximum(prediction, 0.0)


def _period_dates(length: int, frequency: Frequency, start: date = date(2000, 1, 1)) -> list[date]:
    dates = pd.date_range(start=start, periods=length, freq="MS" if frequency == "monthly" else "W-MON")
    return [stamp.date() for stamp in dates]


def _metrics(actual: np.ndarray, predicted: np.ndarray) -> ModelMetrics:
    errors = np.asarray(predicted, dtype=float) - np.asarray(actual, dtype=float)
    return ModelMetrics(
        mae=round(float(np.mean(np.abs(errors))), 4),
        rmse=round(float(math.sqrt(np.mean(np.square(errors)))), 4),
    )


def _split_sizes(length: int) -> tuple[int, int, int]:
    test_size = max(2, int(math.ceil(length * 0.2)))
    validation_size = max(2, int(math.ceil(length * 0.2)))
    train_size = length - validation_size - test_size
    return train_size, validation_size, test_size


def _candidate_forecasters() -> list[Forecaster]:
    return [ProphetForecaster(), XGBoostLagForecaster()]


def _evaluate_forecaster(
    forecaster: Forecaster,
    series: np.ndarray,
    train_size: int,
    validation_size: int,
    test_size: int,
    frequency: Frequency,
    history_start: date,
) -> ModelEvaluation:
    validation_start = train_size
    test_start = train_size + validation_size
    try:
        # Each fold sees only the past. The validation and test blocks never overlap.
        def backtest(start, end):
            estimates = []
            for origin in range(start, end):
                estimates.append(forecaster.predict(series[:origin], 1, frequency, history_start)[0])
            return _metrics(series[start:end], np.array(estimates))

        validation_metrics = backtest(validation_start, test_start)
        test_metrics = backtest(test_start, test_start + test_size)
        return ModelEvaluation(forecaster.name, validation_metrics, test_metrics, True)
    except Exception as exc:
        return ModelEvaluation(
            forecaster.name,
            ModelMetrics(mae=None, rmse=None),
            ModelMetrics(mae=None, rmse=None),
            False,
            type(exc).__name__,
        )


def _is_contiguous(observations: list[DemandObservation], frequency: Frequency) -> bool:
    if len(observations) < 2:
        return True
    periods = pd.PeriodIndex(
        [pd.Timestamp(observation.period) for observation in observations],
        freq="M" if frequency == "monthly" else "W-SUN",
    )
    return bool(np.all(np.diff(periods.asi8) == 1))


def history_is_contiguous(observations: list[DemandObservation], frequency: Frequency) -> bool:
    return _is_contiguous(observations, frequency)


def evaluate_forecasters(
    observations: list[DemandObservation],
    *,
    frequency: Frequency,
    minimum_observations: int | None = None,
) -> tuple[ModelEvaluation | None, tuple[ModelEvaluation, ...], tuple[int, int, int] | None]:
    required = minimum_observations or (24 if frequency == "monthly" else 52)
    if len(observations) < required or not _is_contiguous(observations, frequency):
        return None, (), None
    series = np.asarray([item.count for item in observations], dtype=float)
    train_size, validation_size, test_size = _split_sizes(len(series))
    if train_size < 8:
        return None, (), None
    baseline = _evaluate_forecaster(
        LastValueForecaster(), series, train_size, validation_size, test_size, frequency,
        observations[0].period,
    )
    candidates = tuple(
        _evaluate_forecaster(
            candidate, series, train_size, validation_size, test_size, frequency, observations[0].period
        )
        for candidate in _candidate_forecasters()
    )
    return baseline, candidates, (train_size, validation_size, test_size)


def forecast_from_history(
    observations: list[DemandObservation],
    *,
    frequency: Frequency,
    horizon: int,
    minimum_observations: int | None = None,
) -> ForecastResult:
    required = minimum_observations or (24 if frequency == "monthly" else 52)
    start = observations[0].period if observations else None
    end = observations[-1].period if observations else None
    if horizon < 1:
        raise ValueError("horizon must be at least one")
    if len(observations) < required:
        return _insufficient(observations, frequency, required, "Insufficient historical observations.")
    if not _is_contiguous(observations, frequency):
        return _insufficient(observations, frequency, required, "Historical observations contain missing periods.")

    baseline, candidates, sizes = evaluate_forecasters(
        observations,
        frequency=frequency,
        minimum_observations=required,
    )
    if baseline is None or sizes is None:
        return _insufficient(observations, frequency, required, "Insufficient training observations after chronological splitting.")

    series = np.asarray([item.count for item in observations], dtype=float)
    train_size, validation_size, test_size = sizes
    baseline_test = baseline.test
    validation_winners = [
        item
        for item in candidates
        if item.available
        and item.validation.mae < baseline.validation.mae
        and item.validation.rmse < baseline.validation.rmse
    ]
    selected_evaluation: ModelEvaluation = baseline
    selected_forecaster: Forecaster = LastValueForecaster()
    selected_name = baseline.model_name
    selected_version = LastValueForecaster.version
    status: Literal["forecasted", "insufficient_history", "no_model_improvement"] = "forecasted"
    if validation_winners:
        candidate_evaluation = min(
            validation_winners,
            key=lambda item: (item.validation.mae, item.validation.rmse),
        )
        if candidate_evaluation.model_name == ProphetForecaster.name:
            candidate_forecaster: Forecaster = ProphetForecaster()
        else:
            candidate_forecaster = XGBoostLagForecaster()
        test_beats_baseline = (
            candidate_evaluation.test.mae is not None
            and candidate_evaluation.test.rmse is not None
            and baseline_test.mae is not None
            and baseline_test.rmse is not None
            and candidate_evaluation.test.mae < baseline_test.mae
            and candidate_evaluation.test.rmse < baseline_test.rmse
        )
        if test_beats_baseline:
            selected_evaluation = candidate_evaluation
            selected_forecaster = candidate_forecaster
            selected_name = candidate_forecaster.name
            selected_version = candidate_forecaster.version
        else:
            status = "no_model_improvement"
    elif any(item.available for item in candidates):
        status = "no_model_improvement"

    combined_train_history = series
    forecast = selected_forecaster.predict(
        combined_train_history,
        horizon,
        frequency,
        observations[0].period,
    )
    forecast_periods = _future_periods(observations[-1].period, horizon, frequency)
    # Match each lead time to observed rolling-origin errors. Do not invent a
    # band at leads with fewer than five past outcomes.
    errors = [[] for _ in range(horizon)]
    for origin in range(train_size, len(series)):
        actual = series[origin:origin + horizon]
        fitted = selected_forecaster.predict(series[:origin], len(actual), frequency, observations[0].period)
        for lead, error in enumerate(np.abs(fitted - actual)):
            errors[lead].append(float(error))
    points = []
    for period, value, history in zip(forecast_periods, forecast, errors, strict=True):
        estimate = max(0, int(round(float(value))))
        width = math.ceil(float(np.quantile(history, 0.8, method="higher"))) if len(history) >= 5 else None
        points.append(ForecastPoint(period, estimate,
                                    max(0, estimate - width) if width is not None else None,
                                    estimate + width if width is not None else None))
    forecast_points = tuple(points)
    limitation = (
        "Model output is an estimate based only on observed, non-demo job-skill records. "
        "It is not a guaranteed future outcome. The ML model is selected only when both MAE and RMSE beat the baseline on validation and held-out test periods."
    )
    return ForecastResult(
        status=status,
        frequency=frequency,
        observations=len(observations),
        required_observations=required,
        observed_start=start,
        observed_end=end,
        training_observations=len(combined_train_history),
        training_through=observations[-1].period,
        selected_model=selected_name,
        selected_model_version=selected_version,
        baseline_evaluation=baseline,
        candidate_evaluations=candidates,
        selected_test_metrics=selected_evaluation.test,
        model_improved_over_baseline=selected_name != LastValueForecaster.name,
        forecasts=forecast_points,
        limitation=limitation,
    )


def _future_periods(last_period: date, horizon: int, frequency: Frequency) -> list[date]:
    if frequency == "monthly":
        next_period = pd.Timestamp(last_period).to_period("M") + 1
        return [period.to_timestamp().date() for period in pd.period_range(next_period, periods=horizon, freq="M")]
    last_week = pd.Timestamp(last_period).to_period("W-SUN")
    return [(last_week + offset).start_time.date() for offset in range(1, horizon + 1)]


def _insufficient(
    observations: list[DemandObservation],
    frequency: Frequency,
    required: int,
    reason: str,
) -> ForecastResult:
    return ForecastResult(
        status="insufficient_history",
        frequency=frequency,
        observations=len(observations),
        required_observations=required,
        observed_start=observations[0].period if observations else None,
        observed_end=observations[-1].period if observations else None,
        training_observations=0,
        training_through=None,
        selected_model=None,
        selected_model_version=None,
        baseline_evaluation=None,
        candidate_evaluations=(),
        selected_test_metrics=None,
        model_improved_over_baseline=False,
        forecasts=(),
        limitation=reason,
    )

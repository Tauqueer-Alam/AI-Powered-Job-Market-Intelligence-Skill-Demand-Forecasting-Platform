from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

ForecastFrequency = Literal["weekly", "monthly"]
ForecastStatus = Literal["forecasted", "no_model_improvement", "insufficient_history", "not_trained"]


class SkillGapRequest(BaseModel):
    model_config = {"str_strip_whitespace": True}
    location: str | None = Field(default=None, max_length=160)
    target_role: str = Field(min_length=2, max_length=200)
    existing_skills: list[str] | None = Field(default=None, max_length=100)
    minimum_role_jobs: int = Field(default=3, ge=1, le=10000)


class DemandedSkill(BaseModel):
    skill_id: UUID
    skill: str
    category: str | None
    job_count: int


class SkillGapItem(BaseModel):
    skill_id: UUID
    skill: str
    category: str | None
    job_count: int
    demand_share: float
    priority: Literal["high", "medium", "low"]


class SkillGapResponse(BaseModel):
    status: Literal["ok", "insufficient_role_data"]
    target_role: str
    user_skills: list[str]
    matched_skills: list[str]
    missing_skills: list[SkillGapItem]
    role_job_sample_size: int
    role_skill_sample_size: int
    minimum_role_jobs: int
    limitation: str


class RoleSkillDemand(BaseModel):
    skill: str
    category: str | None
    job_count: int
    share_of_role_jobs_with_skills: float


class RoleSkillGroup(BaseModel):
    role: str
    role_job_sample_size: int
    role_skill_sample_size: int
    skills: list[RoleSkillDemand]


class RoleSkillComparisonResponse(BaseModel):
    groups: list[RoleSkillGroup]
    role_count: int
    total_job_sample_size: int
    limitation: str


class SkillCombination(BaseModel):
    first_skill: str
    first_category: str | None
    second_skill: str
    second_category: str | None
    co_occurring_job_count: int
    share_of_skill_bearing_jobs: float


class SkillCombinationResponse(BaseModel):
    sample_size: int
    jobs_with_skill_data: int
    combinations: list[SkillCombination]
    limitation: str


class ForecastMetric(BaseModel):
    mae: float | None
    rmse: float | None


class ModelScore(BaseModel):
    model_name: str
    validation: ForecastMetric
    test: ForecastMetric
    available: bool
    error: str | None = None


class HistoricalDemandPoint(BaseModel):
    period: date
    observed_job_count: int
    total_postings: int
    share_percent: float
    comparable: bool


class PredictedDemandPoint(BaseModel):
    period: date
    predicted_job_count: int
    lower_bound: int | None = None
    upper_bound: int | None = None


class ForecastTrainingResponse(BaseModel):
    skill_id: UUID
    skill: str
    status: ForecastStatus
    frequency: ForecastFrequency
    horizon: int
    observations: int
    required_observations: int
    observed_start: date | None
    observed_end: date | None
    training_observations: int
    training_through: date | None
    selected_model: str | None
    selected_model_version: str | None
    baseline_evaluation: ModelScore | None
    candidate_evaluations: list[ModelScore]
    selected_test_metrics: ForecastMetric | None
    model_improved_over_baseline: bool
    historical: list[HistoricalDemandPoint]
    forecast: list[PredictedDemandPoint]
    guaranteed_outcome: bool = False
    limitation: str


class StoredForecastResponse(BaseModel):
    eligible_periods: int
    observations: int
    skill_id: UUID
    skill: str
    frequency: ForecastFrequency
    historical: list[HistoricalDemandPoint]
    forecast: list[PredictedDemandPoint]
    selected_model: str | None
    model_version: str | None
    training_observations: int | None
    training_through: date | None
    validation_metrics: dict[str, object] | None
    generated_at: datetime | None
    status: ForecastStatus
    required_observations: int
    limitation: str

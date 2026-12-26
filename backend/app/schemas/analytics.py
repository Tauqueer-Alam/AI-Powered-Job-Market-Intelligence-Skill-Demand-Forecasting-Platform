from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel


class AnalyticsMetadata(BaseModel):
    sample_size: int
    dated_sample_size: int
    undated_sample_size: int
    requested_start_date: date | None
    requested_end_date: date | None
    observed_start_date: date | None
    observed_end_date: date | None
    filters: dict[str, str | int | None]
    generated_at: datetime


class AnalyticsOverview(BaseModel):
    metadata: AnalyticsMetadata
    total_jobs: int
    total_companies: int
    total_locations: int = 0
    total_skills: int = 0
    snippet_jobs: int = 0
    countries: list[str] = []
    jobs_with_skill_data: int
    skill_extraction_coverage: float | None
    job_growth_percent: float | None = None
    growth_status: str = "insufficient_historical_data"
    growth_as_of: date | None = None
    growth_boards: int = 0
    growth_previous: int | None = None
    growth_current: int | None = None


class DistributionItem(BaseModel):
    label: str
    count: int


class DistributionResponse(BaseModel):
    metadata: AnalyticsMetadata
    distribution: list[DistributionItem]
    missing_count: int = 0


class SkillDemandItem(BaseModel):
    skill: str
    category: str | None
    job_count: int


class SkillDemandResponse(BaseModel):
    metadata: AnalyticsMetadata
    jobs_with_skill_data: int
    distribution: list[SkillDemandItem]


class SalaryBand(BaseModel):
    currency: str
    salary_period: str
    is_predicted: bool | None
    sample_count: int
    reported_min: float | None
    median_representative_salary: float | None
    reported_max: float | None
    representative_salary_q1: float | None
    representative_salary_q3: float | None


class VerifiedSalarySummary(BaseModel):
    valid_salary_records: int
    median_salary: float | None
    average_salary: float | None
    minimum_salary: float | None
    maximum_salary: float | None
    currency: str | None
    salary_period: str | None


class ProviderSourceStat(BaseModel):
    provider: str
    collected_jobs: int
    unique_jobs: int
    usable_descriptions: int
    extracted_skill_jobs: int
    last_successful_sync: datetime | None


class SourceCheck(BaseModel):
    source: str
    checked_at: datetime
    checked_boards: int
    failures: list[str]
    sampled: bool


class DataSourceStatsResponse(BaseModel):
    checks: list[SourceCheck] = []
    status_counts: dict[str, int] = {}
    indexed_jobs: int = 0
    providers: list[ProviderSourceStat]
    total_collected_jobs: int
    unique_jobs: int
    usable_descriptions: int
    jobs_with_extracted_skills: int
    last_successful_sync: datetime | None
    refresh_status: str
    live_search: str | None = None


class SalaryAnalysisResponse(BaseModel):
    metadata: AnalyticsMetadata
    jobs_with_salary: int
    missing_salary_count: int
    groups: list[SalaryBand]
    methodology: str
    verified_summary: VerifiedSalarySummary | None = None


class TrendPoint(BaseModel):
    period: str
    count: int


class PeriodSummary(TrendPoint):
    companies: int
    locations: int
    skills: int


class SourceTrend(BaseModel):
    source: str
    dated_count: int
    peak_date: date
    peak_count: int
    breakdown: list[PeriodSummary]


class JobTrendResponse(BaseModel):
    metadata: AnalyticsMetadata
    interval: Literal["daily", "weekly", "monthly"]
    excluded_dates: int = 0
    undated_job_count: int
    series: list[TrendPoint]
    breakdown: list[PeriodSummary] = []
    sources: list[SourceTrend] = []


class EmergingSkillItem(BaseModel):
    skill: str
    category: str | None
    previous_job_count: int
    current_job_count: int
    share_change_pp: float
    change_count: int
    change_percent: float | None
    label: Literal["increased", "newly_observed"]


class EmergingSkillsResponse(BaseModel):
    metadata: AnalyticsMetadata
    status: Literal["ok", "insufficient_history"]
    previous_period_start: date
    previous_period_end: date
    current_period_start: date
    current_period_end: date
    previous_sample_size: int
    current_sample_size: int
    previous_skill_sample_size: int
    current_skill_sample_size: int
    minimum_skill_sample_size: int
    distribution: list[EmergingSkillItem]

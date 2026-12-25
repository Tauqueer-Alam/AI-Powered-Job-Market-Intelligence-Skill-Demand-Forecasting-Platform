from datetime import datetime
from decimal import Decimal
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ProviderJob(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str = Field(min_length=1, max_length=80)
    source_job_id: str = Field(min_length=1, max_length=240)
    title: str = Field(min_length=1, max_length=300)
    description: str | None = None
    description_is_snippet: bool = False
    company_name: str | None = Field(default=None, max_length=240)
    location: str | None = Field(default=None, max_length=240)
    country_code: str = Field(min_length=2, max_length=2)
    employment_type: str | None = Field(default=None, max_length=40)
    salary_min: Decimal | None = Field(None, ge=0, max_digits=14, decimal_places=2)
    salary_max: Decimal | None = Field(None, ge=0, max_digits=14, decimal_places=2)
    salary_currency: str | None = Field(default=None, max_length=3)
    salary_period: str | None = Field(default=None, max_length=20)
    salary_is_predicted: bool | None = None
    posted_at: datetime | None = None
    source_url: str | None = None
    metadata: dict[str, object] = Field(default_factory=dict)


    @model_validator(mode="after")
    def validate_bounds(self):
        if self.salary_min is not None and self.salary_max is not None and self.salary_min > self.salary_max:
            raise ValueError("Salary bounds are reversed")
        return self


class ProviderSearchPage(BaseModel):
    source: str
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_results: int = Field(ge=0)
    jobs: list[ProviderJob]


class JobProvider(Protocol):
    source_name: str

    def search(
        self,
        *,
        country: str,
        title: str | None,
        keywords: str | None,
        location: str | None,
        page: int,
        page_size: int,
    ) -> ProviderSearchPage: ...

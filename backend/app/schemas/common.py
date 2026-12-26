from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic import EmailStr, SecretStr
from typing import Literal


class HealthResponse(BaseModel):
    status: str
    service: str


class ReadinessResponse(BaseModel):
    status: str
    database: str


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: list[dict[str, object]] | dict[str, object] | None = None
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class ORMResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserRead(ORMResponse):
    id: UUID
    email: str
    role: str
    is_active: bool
    created_at: datetime


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: SecretStr = Field(min_length=12, max_length=128)

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Full name cannot be blank")
        return normalized


class LoginRequest(BaseModel):
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserRead


class UserProfileRead(ORMResponse):
    user_id: UUID
    full_name: str | None
    education: str | None
    experience: str | None
    location: str | None
    experience_level: str | None
    target_role: str | None
    skills: list[str]
    career_interests: list[str]
    updated_at: datetime


class UserProfileUpdate(BaseModel):
    model_config = {"str_strip_whitespace": True}
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    education: str | None = Field(default=None, max_length=10000)
    experience: str | None = Field(default=None, max_length=20000)
    location: str | None = Field(default=None, max_length=200)
    experience_level: str | None = Field(default=None, max_length=40)
    target_role: str | None = Field(default=None, max_length=160)
    skills: list[str] | None = Field(default=None, max_length=100)
    career_interests: list[str] | None = Field(default=None, max_length=50)

    @field_validator("career_interests")
    @classmethod
    def normalize_interests(cls, value):
        return list(dict.fromkeys(item for item in (value or []) if item))


class PasswordUpdate(BaseModel):
    current_password: SecretStr = Field(min_length=1, max_length=128)
    new_password: SecretStr = Field(min_length=12, max_length=128)


class JobRead(ORMResponse):
    id: UUID | None = None
    company_id: UUID | None = None
    source: str
    source_job_id: str
    title: str
    description: str | None = None
    description_is_snippet: bool
    source_url: str | None = None
    company_name: str | None = None
    location: str | None
    country_code: str | None
    employment_type: str | None = None
    salary_min: Decimal | None
    salary_max: Decimal | None
    salary_currency: str | None
    salary_period: str | None
    salary_is_predicted: bool | None = None
    posted_at: datetime | None
    first_seen_at: datetime | None = None
    last_seen_at: datetime | None = None
    availability: str | None = None
    work_mode: str | None = None
    demo_data: bool = False


class JobAttribution(BaseModel):
    label: str
    href: str
    minimum_width_px: int
    minimum_height_px: int


class JobSearchResponse(BaseModel):
    source: str
    data_mode: Literal["live", "demo"]
    total_results: int
    page: int
    page_size: int
    persisted: bool
    jobs: list[JobRead]
    attribution: JobAttribution | None = None
    notice: str | None = None


class SkillRead(ORMResponse):
    id: UUID
    canonical_name: str
    slug: str
    category: str | None


class JobSkillRead(BaseModel):
    canonical_name: str
    category: str
    confidence: float
    extraction_method: str
    extractor_version: str


class PaginationQuery(BaseModel):
    limit: int = Field(default=20, ge=1, le=100)
    cursor: str | None = None

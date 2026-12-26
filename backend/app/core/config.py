from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "TalentTrend AI"
    app_version: str = "0.2.0"
    environment: str = "development"
    database_url: str = "postgresql+psycopg://talenttrend:talenttrend@localhost:5432/talenttrend"
    cors_origins: list[str] = ["http://localhost:5173"]
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.1-flash-lite"
    gemini_fallback_model: str = "gemini-flash-lite-latest"
    rag_local_only: bool = True
    rag_index_directory: str = str(BACKEND_ROOT / "rag_data")
    rag_embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    rag_onnx_directory: Path | None = None
    rag_retrieval_top_k: int = Field(default=5, ge=1, le=20)
    rag_career_knowledge_directory: str = str(BACKEND_ROOT / "career_knowledge")
    adzuna_api_key: str | None = None
    adzuna_api_enabled: bool = False
    adzuna_persistence_allowed: bool = False
    adzuna_country: str = "in"
    adzuna_requests_per_minute: int = Field(default=5, gt=0, le=60)
    adzuna_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    jsearch_api_key: str | None = None
    jsearch_api_host: str = "jsearch.p.rapidapi.com"
    jsearch_api_enabled: bool = False
    jsearch_persistence_allowed: bool = False
    jsearch_requests_per_minute: int = Field(default=10, gt=0, le=60)
    jsearch_timeout_seconds: float = Field(default=30.0, gt=0, le=60)
    jsearch_daily_budget: int = Field(default=5, ge=0, le=10000)
    demo_data_enabled: bool = True
    job_collection_enabled: bool = False
    job_collection_interval_hours: int = Field(default=24, ge=1, le=168)
    job_collection_query: str = "software engineer"
    job_collection_location: str = ""
    forecast_min_monthly_observations: int = Field(default=24, ge=12, le=240)
    forecast_min_weekly_observations: int = Field(default=52, ge=24, le=520)
    forecast_max_horizon: int = Field(default=12, ge=1, le=52)
    log_level: str = "INFO"
    jwt_secret_key: SecretStr | None = None
    access_token_minutes: int = Field(default=15, gt=0, le=60)
    refresh_token_days: int = Field(default=30, gt=0, le=365)

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    @field_validator("rag_index_directory", "rag_career_knowledge_directory", mode="before")
    @classmethod
    def resolve_rag_path(cls, value: str) -> str:
        path = Path(value)
        return str(path if path.is_absolute() else BACKEND_ROOT / path)

    # Accept both the preferred variable and Adzuna's original app_id spelling.
    adzuna_app_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("ADZUNA_APP_ID", "ADZUNA_APPID"),
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()

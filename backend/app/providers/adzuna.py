from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
import logging
import time
from typing import Callable

import httpx
from pydantic import ValidationError

from app.core.exceptions import ApplicationError
from app.providers.limits import reserve_request
from app.providers.base import ProviderJob, ProviderSearchPage

logger = logging.getLogger(__name__)
API_ROOT = "https://api.adzuna.com/v1/api"


class AdzunaClient:
    source_name = "adzuna"

    def __init__(
        self,
        *,
        app_id: str,
        api_key: str,
        requests_per_minute: int = 5,
        timeout_seconds: float = 10,
        max_retries: int = 2,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._app_id = app_id
        self._api_key = api_key
        self._interval = 60 / requests_per_minute
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._transport = transport
        self._sleep = sleep
        self._clock = clock
        self._last_request_at: float | None = None

    def __enter__(self) -> "AdzunaClient":
        self._client = httpx.Client(
            timeout=httpx.Timeout(self._timeout_seconds),
            transport=self._transport,
            headers={"Accept": "application/json"},
        )
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self._client.close()

    def _pace(self) -> None:
        if self._transport is None:
            if self._last_request_at is not None:
                self._sleep(max(0, self._interval - (self._clock() - self._last_request_at)))
            reserve_request(self.source_name, self._interval)
            return
        if self._last_request_at is None:
            return
        remaining = self._interval - (self._clock() - self._last_request_at)
        if remaining > 0:
            self._sleep(remaining)

    @staticmethod
    def _retry_delay(value: str | None, attempt: int) -> float:
        if value:
            try:
                return min(30.0, max(0.0, float(value)))
            except ValueError:
                try:
                    retry_at = parsedate_to_datetime(value)
                    if retry_at.tzinfo is None:
                        retry_at = retry_at.replace(tzinfo=UTC)
                    return min(30.0, max(0.0, (retry_at - datetime.now(UTC)).total_seconds()))
                except (TypeError, ValueError, OverflowError):
                    pass
        return min(2**attempt, 30)

    def search(
        self,
        *,
        country: str,
        title: str | None,
        keywords: str | None,
        location: str | None,
        page: int,
        page_size: int,
    ) -> ProviderSearchPage:
        if not hasattr(self, "_client"):
            raise RuntimeError("AdzunaClient must be used as a context manager")
        country = country.lower()
        if len(country) != 2 or not country.isalpha():
            raise ApplicationError(422, "invalid_country", "Country must be a two-letter code")

        terms = " ".join(part.strip() for part in (title, keywords) if part and part.strip())
        params: dict[str, str | int] = {
            "app_id": self._app_id,
            "app_key": self._api_key,
            "results_per_page": page_size,
            "content-type": "application/json",
        }
        if terms:
            params["what"] = terms
        if location and location.strip():
            params["where"] = location.strip()

        url = f"{API_ROOT}/jobs/{country}/search/{page}"
        response: httpx.Response | None = None
        for attempt in range(self._max_retries + 1):
            self._pace()
            self._last_request_at = self._clock()
            try:
                response = self._client.get(url, params=params)
            except httpx.TimeoutException as exc:
                logger.warning("Adzuna request timed out country=%s page=%s", country, page)
                if attempt < self._max_retries:
                    self._sleep(min(2**attempt, 30))
                    continue
                raise ApplicationError(504, "job_provider_timeout", "Job provider timed out") from exc
            except httpx.RequestError as exc:
                logger.warning("Adzuna request failed error=%s", type(exc).__name__)
                raise ApplicationError(502, "job_provider_unavailable", "Job provider request failed") from exc

            if response.status_code == 429 or response.status_code in {500, 502, 503, 504}:
                if attempt < self._max_retries:
                    self._sleep(self._retry_delay(response.headers.get("Retry-After"), attempt))
                    continue
                if response.status_code == 429:
                    raise ApplicationError(503, "job_provider_rate_limited", "Job provider rate limit reached")
            break

        if response is None:
            raise ApplicationError(502, "job_provider_unavailable", "Job provider request failed")
        if response.status_code >= 400:
            logger.warning("Adzuna returned status=%s country=%s page=%s", response.status_code, country, page)
            raise ApplicationError(502, "job_provider_error", "Job provider returned an error")
        try:
            body = response.json()
        except ValueError as exc:
            raise ApplicationError(502, "invalid_job_provider_response", "Job provider returned invalid JSON") from exc
        if not isinstance(body, dict) or not isinstance(body.get("results"), list):
            raise ApplicationError(502, "invalid_job_provider_response", "Job provider response is missing results")

        jobs: list[ProviderJob] = []
        invalid_count = 0
        for raw in body["results"]:
            try:
                jobs.append(self._normalize(raw, country))
            except (ValidationError, TypeError, ValueError):
                invalid_count += 1
        if invalid_count:
            logger.warning("Skipped invalid Adzuna records count=%s country=%s", invalid_count, country)

        total = body.get("count", len(jobs))
        if not isinstance(total, int) or total < 0:
            total = len(jobs)
        return ProviderSearchPage(
            source=self.source_name,
            page=page,
            page_size=page_size,
            total_results=total,
            jobs=jobs,
        )

    @staticmethod
    def _normalize(raw: object, country: str) -> ProviderJob:
        if not isinstance(raw, dict):
            raise TypeError("job record must be an object")
        external_id = raw.get("id")
        title = raw.get("title")
        if external_id is None or title is None:
            raise ValueError("job id and title are required")

        company_data = raw.get("company")
        company_name = company_data.get("display_name") if isinstance(company_data, dict) else None
        location_data = raw.get("location")
        location_name = location_data.get("display_name") if isinstance(location_data, dict) else None
        category_data = raw.get("category")
        metadata: dict[str, object] = {}
        if isinstance(category_data, dict):
            if isinstance(category_data.get("tag"), str):
                metadata["category_tag"] = category_data["tag"]
            if isinstance(category_data.get("label"), str):
                metadata["category_label"] = category_data["label"]
        predicted_salary = raw.get("salary_is_predicted")
        salary_is_predicted = None
        if predicted_salary is not None:
            if isinstance(predicted_salary, bool):
                salary_is_predicted = predicted_salary
            elif isinstance(predicted_salary, (int, str)) and str(predicted_salary) in {"0", "1"}:
                salary_is_predicted = str(predicted_salary) == "1"
            if salary_is_predicted is not None:
                metadata["salary_is_predicted"] = salary_is_predicted

        created = raw.get("created")
        posted_at = None
        if isinstance(created, str):
            posted_at = datetime.fromisoformat(created.replace("Z", "+00:00"))

        return ProviderJob(
            source="adzuna",
            source_job_id=str(external_id),
            title=str(title).strip(),
            description=raw.get("description") if isinstance(raw.get("description"), str) else None,
            description_is_snippet=True,
            company_name=company_name,
            location=location_name,
            country_code=country,
            employment_type=raw.get("contract_type") or raw.get("contract_time"),
            salary_min=raw.get("salary_min"),
            salary_max=raw.get("salary_max"),
            salary_is_predicted=salary_is_predicted,
            posted_at=posted_at,
            source_url=raw.get("redirect_url") if isinstance(raw.get("redirect_url"), str) else None,
            metadata=metadata,
        )

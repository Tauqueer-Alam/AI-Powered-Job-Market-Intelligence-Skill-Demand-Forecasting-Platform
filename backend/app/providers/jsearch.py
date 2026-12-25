from datetime import datetime
from hashlib import sha256
import logging
import time
from typing import Callable

import httpx

from app.core.exceptions import ApplicationError
from app.providers.limits import reserve_request
from app.providers.base import ProviderJob, ProviderSearchPage

logger = logging.getLogger(__name__)


class JSearchClient:
    source_name = "jsearch"

    def __init__(
        self,
        *,
        api_key: str,
        api_host: str = "jsearch.p.rapidapi.com",
        requests_per_minute: int = 10,
        timeout_seconds: float = 15,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._api_key = api_key
        self._api_host = api_host
        self._interval = 60 / requests_per_minute
        self._timeout_seconds = timeout_seconds
        self._transport = transport
        self._sleep = sleep
        self._clock = clock
        self._last_request_at: float | None = None

    def __enter__(self) -> "JSearchClient":
        self._client = httpx.Client(
            timeout=httpx.Timeout(self._timeout_seconds),
            transport=self._transport,
            headers={
                "X-RapidAPI-Key": self._api_key,
                "X-RapidAPI-Host": self._api_host,
                "Accept": "application/json",
            },
        )
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self._client.close()

    def _pace(self) -> None:
        if self._transport is None:
            reserve_request(self.source_name, self._interval)
            return
        if self._last_request_at is None:
            return
        remaining = self._interval - (self._clock() - self._last_request_at)
        if remaining > 0:
            self._sleep(remaining)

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
            raise RuntimeError("JSearchClient must be used as a context manager")

        country = country.lower()
        if len(country) != 2 or not country.isalpha():
            raise ApplicationError(422, "invalid_country", "Country must be a two-letter code")

        terms = " ".join(part.strip() for part in (title, keywords) if part and part.strip())
        if location and location.strip():
            terms = f"{terms} in {location.strip()}" if terms else f"jobs in {location.strip()}"

        params: dict[str, str | int] = {
            "query": terms or "jobs",
            "page": page,
            "num_pages": 1,
            "country": country,
            "date_posted": "all",
        }

        self._pace()
        self._last_request_at = self._clock()
        try:
            response = self._client.get(
                f"https://{self._api_host}/search-v2",
                params=params,
            )
        except httpx.TimeoutException as exc:
            raise ApplicationError(504, "JSEARCH_PROVIDER_SERVER_ERROR", "JSearch request timed out") from exc
        except httpx.RequestError as exc:
            raise ApplicationError(502, "job_provider_unavailable", "JSearch request failed") from exc

        if response.status_code == 403:
            raise ApplicationError(403, "JSEARCH_SUBSCRIPTION_OR_PERMISSION_ERROR", "JSearch subscription or API permission is missing")
        if response.status_code == 404:
            raise ApplicationError(404, "JSEARCH_ENDPOINT_NOT_FOUND", "JSearch endpoint does not exist")
        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")
            details = {"retry_after": retry_after} if retry_after else None
            raise ApplicationError(429, "JSEARCH_RATE_LIMIT_EXCEEDED", "JSearch API request quota or rate limit exceeded", details)
        if 500 <= response.status_code <= 599:
            raise ApplicationError(
                response.status_code,
                "JSEARCH_PROVIDER_SERVER_ERROR",
                "JSearch provider returned a server error",
                {"provider_status": response.status_code},
            )

        if response.status_code >= 400:
            raise ApplicationError(502, "job_provider_error", "JSearch rejected the request")
        try:
            body = response.json()
        except ValueError as exc:
            raise ApplicationError(502, "invalid_job_provider_response", "JSearch returned invalid JSON") from exc

        if not isinstance(body, dict):
            raise ApplicationError(502, "invalid_job_provider_response", "JSearch top-level JSON must be a dictionary")

        data = body.get("data")
        cursor = None
        if data is None:
            raise ApplicationError(502, "invalid_job_provider_response", "JSearch response is missing data")

        if isinstance(data, list):
            raw_jobs = data
        elif isinstance(data, dict):
            raw_jobs = data.get("jobs")
            cursor_value = data.get("cursor")
            if isinstance(cursor_value, str) and cursor_value.strip():
                cursor = cursor_value.strip()
            if raw_jobs is None:
                raise ApplicationError(502, "invalid_job_provider_response", "JSearch data.jobs is missing")
        else:
            raise ApplicationError(502, "invalid_job_provider_response", "JSearch data has an invalid type")

        if not isinstance(raw_jobs, list):
            raise ApplicationError(502, "invalid_job_provider_response", "JSearch job results must be a list")

        jobs = []
        for raw in raw_jobs:
            try:
                jobs.append(self._normalize(raw, country))
            except (AttributeError, TypeError, ValueError):
                continue

        selected = jobs[:page_size]
        total_value = body.get("total")
        total = total_value if isinstance(total_value, int) and total_value >= 0 else len(jobs)

        if not hasattr(self, "_last_cursor"):
            self._last_cursor = None
        self._last_cursor = cursor

        return ProviderSearchPage(
            source=self.source_name,
            page=page,
            page_size=page_size,
            total_results=total,
            jobs=selected,
        )

    @staticmethod
    def _normalize(raw: object, country: str) -> ProviderJob:
        if not isinstance(raw, dict):
            raise TypeError("job record must be an object")

        job_id = raw.get("job_id")
        title = raw.get("job_title")
        if job_id is None or title is None:
            raise ValueError("job id and title are required")

        raw_job_id = str(job_id)
        source_job_id = raw_job_id
        if len(source_job_id) > 240:
            source_job_id = "jsearch-" + sha256(raw_job_id.encode("utf-8")).hexdigest()

        location_parts = [
            raw.get("job_city"),
            raw.get("job_state"),
            raw.get("job_country"),
        ]
        location = ", ".join(str(part).strip() for part in location_parts if isinstance(part, str) and part.strip()) or None

        posted_at = None
        created = raw.get("job_posted_at_datetime_utc")
        if isinstance(created, str):
            try:
                posted_at = datetime.fromisoformat(created.replace("Z", "+00:00"))
            except ValueError:
                posted_at = None

        description = raw.get("job_description")
        if not isinstance(description, str) or not description.strip():
            description = None

        currency = raw.get("job_salary_currency")
        period = raw.get("job_salary_period")

        return ProviderJob(
            source="jsearch",
            source_job_id=source_job_id,
            title=str(title).strip(),
            description=description,
            description_is_snippet=description is None,
            company_name=raw.get("employer_name") if isinstance(raw.get("employer_name"), str) else None,
            location=location,
            country_code=country,
            employment_type=raw.get("job_employment_type") if isinstance(raw.get("job_employment_type"), str) else None,
            salary_min=raw.get("job_min_salary"),
            salary_max=raw.get("job_max_salary"),
            salary_currency=currency.upper()[:3] if isinstance(currency, str) and currency.strip() else None,
            salary_period=period.lower() if isinstance(period, str) and period.strip() else None,
            salary_is_predicted=None,
            posted_at=posted_at,
            source_url=raw.get("job_apply_link") if isinstance(raw.get("job_apply_link"), str) else raw.get("job_google_link") if isinstance(raw.get("job_google_link"), str) else None,
            metadata={
                "provider": "jsearch",
                "raw_job_id": raw_job_id,
                "job_publisher": raw.get("job_publisher"),
                "job_is_remote": raw.get("job_is_remote"),
                "job_offer_expiration_datetime": raw.get("job_offer_expiration_datetime_utc"),
            },
        )

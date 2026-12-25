import json

import httpx
import pytest

from app.core.exceptions import ApplicationError
from app.providers.adzuna import AdzunaClient


def adzuna_record() -> dict:
    return {
        "id": 12345,
        "title": "Data Engineer",
        "description": "A short source-provided description excerpt.",
        "created": "2026-11-01T10:30:00Z",
        "company": {"display_name": "Example Org"},
        "location": {"display_name": "London"},
        "contract_type": "permanent",
        "salary_min": 50000,
        "salary_max": 65000,
        "redirect_url": "https://example.test/jobs/12345",
        "category": {"tag": "it-jobs", "label": "IT Jobs"},
    }


def test_adzuna_search_builds_expected_request_and_normalizes_snippet() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json={"count": 1, "results": [adzuna_record()]})

    with AdzunaClient(
        app_id="test-id",
        api_key="test-key",
        transport=httpx.MockTransport(handler),
        sleep=lambda _: None,
    ) as client:
        result = client.search(
            country="gb",
            title="Data Engineer",
            keywords="Python ETL",
            location="London",
            page=2,
            page_size=10,
        )

    request = captured[0]
    assert request.url.path.endswith("/jobs/gb/search/2")
    assert request.url.params["what"] == "Data Engineer Python ETL"
    assert request.url.params["where"] == "London"
    assert request.url.params["app_id"] == "test-id"
    assert request.url.params["app_key"] == "test-key"
    job = result.jobs[0]
    assert job.source == "adzuna"
    assert job.source_job_id == "12345"
    assert job.description_is_snippet is True
    assert job.company_name == "Example Org"
    assert job.salary_currency is None
    assert result.total_results == 1


def test_adzuna_retries_rate_limit_using_retry_after() -> None:
    calls = 0
    waits: list[float] = []
    clock_values = iter([0.0, 60.0, 60.0])

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": "3"})
        return httpx.Response(200, json={"count": 0, "results": []})

    with AdzunaClient(
        app_id="test-id",
        api_key="test-key",
        transport=httpx.MockTransport(handler),
        sleep=waits.append,
        clock=lambda: next(clock_values),
    ) as client:
        result = client.search(
            country="gb", title=None, keywords=None, location=None, page=1, page_size=20
        )

    assert calls == 2
    assert waits == [3.0]
    assert result.jobs == []


def test_adzuna_exhausted_rate_limit_returns_service_error() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(429))
    with AdzunaClient(
        app_id="test-id",
        api_key="test-key",
        max_retries=0,
        transport=transport,
        sleep=lambda _: None,
    ) as client:
        with pytest.raises(ApplicationError) as error:
            client.search(
                country="gb", title=None, keywords=None, location=None, page=1, page_size=20
            )

    assert error.value.status_code == 503
    assert error.value.code == "job_provider_rate_limited"


def test_adzuna_timeout_returns_gateway_timeout() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("test timeout", request=request)

    with AdzunaClient(
        app_id="test-id",
        api_key="test-key",
        max_retries=0,
        transport=httpx.MockTransport(handler),
        sleep=lambda _: None,
    ) as client:
        with pytest.raises(ApplicationError) as error:
            client.search(
                country="gb", title=None, keywords=None, location=None, page=1, page_size=20
            )

    assert error.value.status_code == 504
    assert error.value.code == "job_provider_timeout"


def test_adzuna_invalid_records_are_skipped_not_fabricated() -> None:
    body = {"count": 2, "results": [adzuna_record(), {"title": "No external ID"}]}
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=json.dumps(body)))

    with AdzunaClient(
        app_id="test-id",
        api_key="test-key",
        transport=transport,
        sleep=lambda _: None,
    ) as client:
        result = client.search(
            country="gb", title=None, keywords=None, location=None, page=1, page_size=20
        )

    assert len(result.jobs) == 1
    assert result.total_results == 2

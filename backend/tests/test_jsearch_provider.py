import httpx
import pytest

from app.core.exceptions import ApplicationError
from app.providers.jsearch import JSearchClient


JOBS = [{
    "job_id": "jsearch-123",
    "job_title": "Python Developer",
    "job_description": "Build FastAPI and PostgreSQL services.",
    "employer_name": "Example Org",
    "job_city": "London",
    "job_state": "England",
    "job_country": "United Kingdom",
    "job_employment_type": "Full-time",
    "job_min_salary": 60000,
    "job_max_salary": 80000,
    "job_salary_currency": "GBP",
    "job_salary_period": "YEAR",
    "job_posted_at_datetime_utc": "2026-12-10T10:30:00Z",
    "job_apply_link": "https://example.test/job/123",
    "job_publisher": "Example Publisher",
}]


def run_mock(body=None, status=200, headers=None):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body, headers=headers or {})

    with JSearchClient(api_key="test-key", transport=httpx.MockTransport(handler), sleep=lambda _: None) as client:
        return client.search(country="gb", title="Python", keywords=None, location="London", page=1, page_size=20)


def test_successful_search_v2_envelope() -> None:
    body = {"status": "OK", "request_id": "test-request", "parameters": {}, "data": {"cursor": "next", "jobs": JOBS}}
    result = run_mock(body)
    assert result.source == "jsearch"
    assert result.total_results == 1
    assert len(result.jobs) == 1
    assert result.jobs[0].source_job_id == "jsearch-123"
    assert result.jobs[0].description_is_snippet is False
    assert result.jobs[0].salary_currency == "GBP"
    assert result.jobs[0].salary_period == "year"


def test_successful_data_array_envelope() -> None:
    result = run_mock({"status": "OK", "data": JOBS})
    assert result.total_results == 1
    assert len(result.jobs) == 1


def test_empty_results_v2_envelope() -> None:
    result = run_mock({"status": "OK", "data": {"cursor": None, "jobs": []}})
    assert result.total_results == 0
    assert result.jobs == []


def test_empty_results_array_envelope() -> None:
    result = run_mock({"status": "OK", "data": []})
    assert result.total_results == 0
    assert result.jobs == []


@pytest.mark.parametrize("body", [
    {},
    {"status": "OK"},
    {"status": "OK", "data": None},
    {"status": "OK", "data": "not-a-container"},
    {"status": "OK", "data": {}},
])
def test_missing_or_invalid_data(body: dict) -> None:
    with pytest.raises(ApplicationError) as error:
        run_mock(body)
    assert error.value.status_code == 502
    assert error.value.code == "invalid_job_provider_response"


def test_invalid_top_level_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[JOBS])
    with JSearchClient(api_key="test-key", transport=httpx.MockTransport(handler), sleep=lambda _: None) as client:
        with pytest.raises(ApplicationError) as error:
            client.search(country="gb", title="Python", keywords=None, location=None, page=1, page_size=20)
    assert error.value.code == "invalid_job_provider_response"


def test_missing_optional_job_fields() -> None:
    sparse = {"job_id": "jsearch-sparse", "job_title": "Backend Engineer"}
    result = run_mock({"status": "OK", "data": {"jobs": [sparse]}})
    assert len(result.jobs) == 1
    assert result.jobs[0].company_name is None
    assert result.jobs[0].description is None
    assert result.jobs[0].description_is_snippet is True
    assert result.jobs[0].salary_currency is None


@pytest.mark.parametrize(("status", "code"), [
    (403, "JSEARCH_SUBSCRIPTION_OR_PERMISSION_ERROR"),
    (404, "JSEARCH_ENDPOINT_NOT_FOUND"),
    (429, "JSEARCH_RATE_LIMIT_EXCEEDED"),
    (500, "JSEARCH_PROVIDER_SERVER_ERROR"),
    (502, "JSEARCH_PROVIDER_SERVER_ERROR"),
    (503, "JSEARCH_PROVIDER_SERVER_ERROR"),
    (504, "JSEARCH_PROVIDER_SERVER_ERROR"),
])
def test_provider_http_errors(status: int, code: str) -> None:
    with pytest.raises(ApplicationError) as error:
        run_mock({"message": "provider detail"}, status=status, headers={"Retry-After": "4"})
    assert error.value.status_code == status
    assert error.value.code == code

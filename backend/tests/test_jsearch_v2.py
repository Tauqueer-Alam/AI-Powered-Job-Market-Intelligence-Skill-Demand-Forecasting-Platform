import httpx
import pytest

from app.core.exceptions import ApplicationError
from app.providers.jsearch_v2 import JSearchV2Client


def test_search_v2_request_and_envelope() -> None:
    captured = []
    body = {"status": "OK", "request_id": "test-request", "parameters": {},
            "data": {"cursor": "next", "jobs": [{
                "job_id": "jsearch-123", "job_title": "Python Developer",
                "job_description": "Build FastAPI and PostgreSQL services.",
                "employer_name": "Example Org", "job_city": "London",
                "job_country": "United Kingdom", "job_salary_currency": "GBP",
                "job_salary_period": "YEAR"}]}}
    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=body)
    with JSearchV2Client(api_key="test-key", transport=httpx.MockTransport(handler), sleep=lambda _: None) as client:
        result = client.search(country="gb", title="Python", keywords=None, location="London", page=1, page_size=20)
    request = captured[0]
    assert request.url.path == "/search-v2"
    assert request.headers["X-RapidAPI-Host"] == "jsearch.p.rapidapi.com"
    assert request.headers["X-RapidAPI-Key"] == "test-key"
    assert request.method == "GET"
    assert len(result.jobs) == 1
    assert result.jobs[0].description_is_snippet is False
    assert result.jobs[0].salary_currency == "GBP"
    assert result.jobs[0].salary_period == "year"


@pytest.mark.parametrize(("status", "code"), [
    (403, "JSEARCH_SUBSCRIPTION_OR_PERMISSION_ERROR"),
    (404, "JSEARCH_ENDPOINT_NOT_FOUND"),
    (429, "JSEARCH_RATE_LIMIT_EXCEEDED"),
    (500, "JSEARCH_PROVIDER_SERVER_ERROR"),
    (502, "JSEARCH_PROVIDER_SERVER_ERROR"),
    (503, "JSEARCH_PROVIDER_SERVER_ERROR"),
    (504, "JSEARCH_PROVIDER_SERVER_ERROR"),
])
def test_status_errors(status: int, code: str) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(status, json={"message": "test"}))
    with JSearchV2Client(api_key="test-key", transport=transport, sleep=lambda _: None) as client:
        with pytest.raises(ApplicationError) as error:
            client.search(country="gb", title="Python", keywords=None, location=None, page=1, page_size=20)
    assert error.value.code == code

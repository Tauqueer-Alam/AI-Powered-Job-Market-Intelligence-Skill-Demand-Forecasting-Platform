import httpx
import pytest

from app.core.exceptions import ApplicationError
from app.providers.jsearch import JSearchClient


@pytest.mark.parametrize(
    ("status", "expected_code"),
    [
        (403, "JSEARCH_SUBSCRIPTION_OR_PERMISSION_ERROR"),
        (404, "JSEARCH_ENDPOINT_NOT_FOUND"),
        (429, "JSEARCH_RATE_LIMIT_EXCEEDED"),
        (500, "JSEARCH_PROVIDER_SERVER_ERROR"),
        (502, "JSEARCH_PROVIDER_SERVER_ERROR"),
        (503, "JSEARCH_PROVIDER_SERVER_ERROR"),
        (504, "JSEARCH_PROVIDER_SERVER_ERROR"),
    ],
)
def test_jsearch_status_errors(status: int, expected_code: str) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(status, json={"message": "test"}))
    with JSearchClient(api_key="test-key", transport=transport, sleep=lambda _: None) as client:
        with pytest.raises(ApplicationError) as error:
            client.search(country="gb", title="Python", keywords=None, location=None, page=1, page_size=20)
    assert error.value.code == expected_code


def test_jsearch_search_v2_response_envelope_is_accepted() -> None:
    body = {
        "status": "OK",
        "request_id": "test-request",
        "parameters": {"query": "python developer"},
        "data": {"cursor": "next", "jobs": [{
            "job_id": "jsearch-123",
            "job_title": "Python Developer",
            "job_description": "Build FastAPI and PostgreSQL services.",
            "employer_name": "Example Org",
            "job_city": "London",
            "job_country": "United Kingdom",
        }]},
    }
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=body))
    with JSearchClient(api_key="test-key", transport=transport, sleep=lambda _: None) as client:
        result = client.search(country="gb", title="Python", keywords=None, location=None, page=1, page_size=20)

    assert result.source == "jsearch"
    assert len(result.jobs) == 1
    assert result.jobs[0].description_is_snippet is False

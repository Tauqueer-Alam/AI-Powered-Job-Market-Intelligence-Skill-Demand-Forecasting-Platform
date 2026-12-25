import httpx

from app.providers.jsearch import JSearchClient


def jsearch_record() -> dict:
    return {
        "job_id": "jsearch-123",
        "job_title": "Python Developer",
        "job_description": "Build FastAPI services with PostgreSQL and Docker.",
        "employer_name": "Example Company",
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
    }


def test_jsearch_search_normalizes_full_description() -> None:
    captured = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json={"data": [jsearch_record()], "total": 1})

    with JSearchClient(
        api_key="test-key",
        transport=httpx.MockTransport(handler),
        sleep=lambda _: None,
    ) as client:
        result = client.search(
            country="gb",
            title="Python",
            keywords="FastAPI",
            location="London",
            page=1,
            page_size=20,
        )

    request = captured[0]
    assert request.url.host == "jsearch.p.rapidapi.com"
    assert request.headers["X-RapidAPI-Key"] == "test-key"
    assert request.url.params["query"] == "Python FastAPI in London"
    assert request.url.params["country"] == "gb"

    job = result.jobs[0]
    assert job.source == "jsearch"
    assert job.source_job_id == "jsearch-123"
    assert job.description_is_snippet is False
    assert job.description == "Build FastAPI services with PostgreSQL and Docker."
    assert job.salary_currency == "GBP"
    assert job.salary_period == "year"

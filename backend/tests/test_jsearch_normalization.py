from app.providers.jsearch import JSearchClient


def test_oversized_jsearch_job_id_is_stably_hashed() -> None:
    raw_job_id = "A" * 500
    job = JSearchClient._normalize(
        {
            "job_id": raw_job_id,
            "job_title": "Python Developer",
            "job_description": "Build FastAPI and PostgreSQL services.",
            "employer_name": "Example Org",
        },
        "gb",
    )
    assert job.source_job_id.startswith("jsearch-")
    assert len(job.source_job_id) == 72
    assert job.metadata["raw_job_id"] == raw_job_id

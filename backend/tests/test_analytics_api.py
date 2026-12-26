from collections.abc import Generator
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models import Company, Job, JobSkill, Skill


@pytest.fixture
def analytics_client() -> Generator[TestClient, None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db() -> Generator[Session, None, None]:
        with test_session() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.state.analytics_test_sessionmaker = test_session
    with TestClient(app) as client:
        seed_analytics_data(test_session)
        yield client
    app.dependency_overrides.clear()
    del app.state.analytics_test_sessionmaker
    engine.dispose()


def seed_analytics_data(test_session: sessionmaker) -> None:
    with test_session() as session:
        northstar = Company(name="Northstar Labs", normalized_name="northstar labs")
        bluebird = Company(name="Bluebird Systems", normalized_name="bluebird systems")
        session.add_all([northstar, bluebird])
        session.flush()

        python = Skill(canonical_name="Python", slug="python", category="Programming Languages", aliases=[])
        postgres = Skill(canonical_name="PostgreSQL", slug="postgresql", category="Databases", aliases=[])
        ml = Skill(canonical_name="Machine Learning", slug="machine-learning", category="AI and Machine Learning", aliases=[])
        llms = Skill(canonical_name="Large Language Models", slug="large-language-models", category="Generative AI", aliases=[])
        session.add_all([python, postgres, ml, llms])
        session.flush()

        rows = [
            {
                "title": "Senior Backend Engineer",
                "location": "Toronto, CA",
                "company": northstar,
                "posted": datetime(2026, 1, 10, tzinfo=UTC),
                "description": "Senior engineer building APIs with Python and PostgreSQL.",
                "salary_min": Decimal("100000"),
                "salary_max": Decimal("120000"),
                "currency": "CAD",
                "period": "year",
                "skills": [python, postgres],
            },
            {
                "title": "Junior Backend Engineer",
                "location": "Toronto, CA",
                "company": northstar,
                "posted": datetime(2026, 1, 20, tzinfo=UTC),
                "description": "Junior role using Python and PostgreSQL.",
                "salary_min": Decimal("70000"),
                "salary_max": Decimal("80000"),
                "currency": "CAD",
                "period": "year",
                "skills": [python],
            },
            {
                "title": "Senior Data Analyst",
                "location": "Montreal, CA",
                "company": bluebird,
                "posted": datetime(2026, 2, 10, tzinfo=UTC),
                "description": "Senior analyst using Python and machine learning.",
                "salary_min": Decimal("40"),
                "salary_max": Decimal("50"),
                "currency": "CAD",
                "period": "hour",
                "skills": [python, ml],
            },
            {
                "title": "Backend Lead",
                "location": "Toronto, CA",
                "company": bluebird,
                "posted": datetime(2026, 2, 20, tzinfo=UTC),
                "description": "Lead platform engineer using machine learning and LLMs.",
                "salary_min": None,
                "salary_max": None,
                "currency": None,
                "period": None,
                "skills": [ml, llms],
            },
            {
                "title": "Product Analyst",
                "location": "Remote",
                "company": None,
                "posted": datetime(2026, 3, 5, tzinfo=UTC),
                "description": "Analyze product performance with LLM tools.",
                "salary_min": Decimal("90000"),
                "salary_max": Decimal("110000"),
                "currency": "USD",
                "period": "year",
                "predicted": True,
                "skills": [llms],
            },
            {
                "title": "Data Intern",
                "location": None,
                "company": None,
                "posted": None,
                "description": "Support data analysis.",
                "salary_min": None,
                "salary_max": None,
                "currency": None,
                "period": None,
                "skills": [],
            },
        ]
        rows.append(
            {
                "source": "demo",
                "title": "[DEMO] Senior ML Engineer",
                "location": "Toronto, CA",
                "company": northstar,
                "posted": datetime(2026, 2, 15, tzinfo=UTC),
                "description": "DEMO DATA ONLY. Python and machine learning.",
                "salary_min": Decimal("999999"),
                "salary_max": Decimal("999999"),
                "currency": "CAD",
                "period": "year",
                "skills": [python, ml],
            }
        )

        for index, row in enumerate(rows):
            job = Job(
                company_id=row["company"].id if row["company"] else None,
                source=row.get("source", "analytics-test"),
                source_job_id=f"analytics-{index}",
                dedupe_hash=f"analytics-{index}".ljust(64, "0"),
                title=row["title"],
                description=row["description"],
                description_is_snippet=False,
                location=row["location"],
                country_code="CA",
                salary_min=row["salary_min"],
                salary_max=row["salary_max"],
                salary_currency=row["currency"],
                salary_period=row["period"],
                salary_is_predicted=row.get("predicted"),
                posted_at=row["posted"],
            )
            session.add(job)
            session.flush()
            for skill in row["skills"]:
                session.add(
                    JobSkill(
                        job_id=job.id,
                        skill_id=skill.id,
                        confidence=Decimal("1.000"),
                        extraction_method="test_fixture",
                        extractor_version="test-v1",
                    )
                )
        session.commit()


def test_analytics_overview_and_filters_use_database_records(analytics_client: TestClient) -> None:
    response = analytics_client.get("/api/v1/analytics/overview")
    filtered = analytics_client.get(
        "/api/v1/analytics/overview",
        params={
            "location": "Toronto",
            "role": "Backend",
            "experience_level": "senior",
            "start_date": "2026-01-01",
            "end_date": "2026-02-28",
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total_jobs"] == 6
    assert body["total_companies"] == 2
    assert body["jobs_with_skill_data"] == 5
    assert body["skill_extraction_coverage"] == pytest.approx(5 / 6)
    assert body["metadata"]["sample_size"] == 6
    assert body["metadata"]["undated_sample_size"] == 1
    assert body["metadata"]["observed_start_date"] == "2026-01-10"
    assert body["metadata"]["observed_end_date"] == "2026-03-05"

    assert filtered.status_code == 200
    assert filtered.json()["total_jobs"] == 1
    assert filtered.json()["metadata"]["filters"]["experience_level"] == "senior"


def test_role_location_company_and_experience_distributions(analytics_client: TestClient) -> None:
    roles = analytics_client.get("/api/v1/analytics/roles").json()
    locations = analytics_client.get("/api/v1/analytics/locations").json()
    companies = analytics_client.get("/api/v1/analytics/companies").json()
    experience = analytics_client.get("/api/v1/analytics/experience").json()

    role_counts = {item["label"]: item["count"] for item in roles["distribution"]}
    assert role_counts["Senior Backend Engineer"] == 1
    assert role_counts["Backend Lead"] == 1
    assert locations["distribution"][0] == {"label": "Toronto, CA", "count": 3}
    assert locations["missing_count"] == 1
    assert companies["distribution"][0]["count"] == 2
    assert companies["missing_count"] == 2
    levels = {item["label"]: item["count"] for item in experience["distribution"]}
    assert levels["Senior"] == 2
    assert levels["Entry-level / Junior"] == 2
    assert levels["Lead / Principal / Staff"] == 1
    assert levels["Unspecified"] == 1


def test_skill_and_programming_language_demand_uses_job_skill_joins(analytics_client: TestClient) -> None:
    skills_response = analytics_client.get("/api/v1/analytics/skills", params={"limit": 10})
    programming_response = analytics_client.get("/api/v1/analytics/programming-languages")

    assert skills_response.status_code == 200
    skill_counts = {item["skill"]: item["job_count"] for item in skills_response.json()["distribution"]}
    assert skill_counts["Python"] == 3
    assert skill_counts["Machine Learning"] == 2
    assert skill_counts["Large Language Models"] == 2
    language_counts = {item["skill"]: item["job_count"] for item in programming_response.json()["distribution"]}
    assert language_counts == {"Python": 3}
    assert programming_response.json()["jobs_with_skill_data"] == 5


def test_category_ranking_filters_before_limiting_and_links_to_the_same_jobs(analytics_client: TestClient) -> None:
    with app.state.analytics_test_sessionmaker.begin() as session:
        soft = Skill(canonical_name="Communication", slug="communication", category="Soft Skills", aliases=[])
        extra = [Skill(canonical_name=f"Tool {i}", slug=f"tool-{i}", category="Databases", aliases=[])
                 for i in range(55)]
        session.add_all([soft, *extra])
        jobs = session.query(Job).filter(Job.source != "demo").order_by(Job.source_job_id).all()
        for job in jobs:
            for skill in [soft, *(extra if job == jobs[0] else [])]:
                session.add(JobSkill(job=job, skill=skill, confidence=1, extraction_method="test", extractor_version="v1"))

    path = "/api/v1/analytics/skills"
    def demand(**params):
        response = analytics_client.get(path, params=params)
        assert response.status_code == 200, response.text
        return response.json()["distribution"]

    all_skills = demand(include_all=True)
    assert len(all_skills) == 60 and all_skills[0]["skill"] == "Communication"
    assert demand(category="Soft Skills") == all_skills[:1]
    assert demand(category="Technical Skills", limit=5) == all_skills[1:6]
    filters = dict(role="Backend", location="Toronto", start_date="2026-01-01", end_date="2026-01-31")
    top = demand(**filters, category="Technical Skills", limit=1)[0]
    assert (top["skill"], top["job_count"]) == ("Python", 2)
    for level, expected in [(None, 2), ("senior", 1)]:
        if level:
            filters["experience_level"] = level
        jobs = analytics_client.get("/api/v1/jobs/library", params={**filters, "skill": top["skill"]}).json()
        assert jobs["total_results"] == expected
        assert all("Backend" in job["title"] for job in jobs["jobs"])


def test_salary_analysis_separates_currency_period_and_missing_values(analytics_client: TestClient) -> None:
    response = analytics_client.get("/api/v1/analytics/salaries")

    assert response.status_code == 200
    body = response.json()
    assert body["jobs_with_salary"] == 4
    assert body["missing_salary_count"] == 2
    groups = {(item["currency"], item["salary_period"], item["is_predicted"]): item for item in body["groups"]}
    assert len(groups) == 3
    annual_cad = groups[("CAD", "year", None)]
    assert annual_cad["sample_count"] == 2
    assert annual_cad["median_representative_salary"] == 92500
    assert groups[("CAD", "hour", None)]["sample_count"] == 1
    assert groups[("USD", "year", True)]["sample_count"] == 1
    assert "no currency conversion" in body["methodology"]


@pytest.mark.parametrize("interval", ["daily", "weekly", "monthly"])
def test_source_trends_preserve_shared_dates_and_distinct_totals(analytics_client, interval):
    with app.state.analytics_test_sessionmaker() as db:
        jobs = db.query(Job).filter(Job.source == "analytics-test").order_by(Job.source_job_id).all()
        jobs[0].source = "greenhouse"
        jobs[1].source = "ashby"
        jobs[1].posted_at = jobs[0].posted_at
        jobs[2].source = "ashby"
        jobs[2].posted_at = jobs[0].posted_at
        db.commit()

    path = "/api/v1/analytics/trends"
    params = {"interval": interval, "end_date": "2026-01-31"}
    original = analytics_client.get(path, params=params).json()
    result = analytics_client.get(path, params={**params, "include_sources": True}).json()
    assert original["sources"] == []
    assert result["breakdown"] == original["breakdown"]
    period = result["breakdown"][0]
    assert (period["count"], period["companies"], period["locations"], period["skills"]) == (3, 2, 2, 3)
    b, a = result["sources"]
    assert (a["source"], a["dated_count"], a["breakdown"][0]["skills"]) == ("greenhouse", 1, 2)
    assert (b["source"], b["dated_count"], b["breakdown"][0]["skills"]) == ("ashby", 2, 2)
    assert b["peak_date"] == "2026-01-10" and b["peak_count"] == 2
    assert a["breakdown"][0]["period"] == b["breakdown"][0]["period"] == period["period"]
    assert result["undated_job_count"] == 1
    empty = analytics_client.get(path, params={"include_sources": True, "role": "No matching title"}).json()
    assert empty["sources"] == empty["breakdown"] == []


def test_weekly_monthly_trends_and_emerging_skill_windows(analytics_client: TestClient) -> None:
    monthly = analytics_client.get(
        "/api/v1/analytics/trends",
        params={"interval": "monthly", "start_date": "2026-01-01", "end_date": "2026-03-31"},
    )
    weekly = analytics_client.get(
        "/api/v1/analytics/trends",
        params={"interval": "weekly", "start_date": "2026-01-01", "end_date": "2026-03-31"},
    )
    from datetime import timedelta
    from app.models.entities import FeedCheck
    with app.state.analytics_test_sessionmaker.begin() as db:
        for i in range(60):
            check = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=i)
            db.add(FeedCheck(day=check.date(), source="greenhouse", board="a", status="complete",
                             checked_at=check, listings=1))
    emerging = analytics_client.get(
        "/api/v1/analytics/emerging-skills",
        params={
            "start_date": "2026-01-01",
            "end_date": "2026-03-01",
            "minimum_skill_sample_size": 2,
        },
    )

    assert monthly.status_code == 200, monthly.text
    assert monthly.json()["series"] == [
        {"period": "2026-01", "count": 2},
        {"period": "2026-02", "count": 2},
        {"period": "2026-03", "count": 1},
    ]
    assert weekly.status_code == 200
    assert len(weekly.json()["series"]) > 1
    assert monthly.json()["undated_job_count"] == 1

    assert emerging.status_code == 200, emerging.text
    emerging_body = emerging.json()
    assert emerging_body["status"] == "ok"
    assert emerging_body["previous_sample_size"] == 2
    assert emerging_body["current_sample_size"] == 2
    assert emerging_body["previous_skill_sample_size"] == 2
    assert emerging_body["current_skill_sample_size"] == 2
    llm = next(item for item in emerging_body["distribution"] if item["skill"] == "Large Language Models")
    assert llm["previous_job_count"] == 0
    assert llm["current_job_count"] == 1
    assert llm["label"] == "newly_observed"
    assert llm["change_percent"] is None


def test_empty_analytics_and_invalid_date_range_are_explicit(analytics_client: TestClient) -> None:
    empty = analytics_client.get("/api/v1/analytics/overview", params={"location": "Mars"})
    invalid = analytics_client.get(
        "/api/v1/analytics/overview",
        params={"start_date": "2026-04-01", "end_date": "2026-03-01"},
    )
    insufficient = analytics_client.get(
        "/api/v1/analytics/emerging-skills",
        params={"start_date": "2026-01-01", "end_date": "2026-03-01", "minimum_skill_sample_size": 10},
    )
    too_short = analytics_client.get(
        "/api/v1/analytics/emerging-skills",
        params={"start_date": "2026-03-01", "end_date": "2026-03-01"},
    )

    assert empty.status_code == 200
    assert empty.json()["total_jobs"] == 0
    assert empty.json()["total_companies"] == 0
    assert empty.json()["skill_extraction_coverage"] is None
    assert empty.json()["metadata"]["observed_start_date"] is None
    assert invalid.status_code == 422
    assert insufficient.status_code == 200
    assert insufficient.json()["status"] == "insufficient_history"
    assert insufficient.json()["distribution"] == []
    assert too_short.status_code == 422

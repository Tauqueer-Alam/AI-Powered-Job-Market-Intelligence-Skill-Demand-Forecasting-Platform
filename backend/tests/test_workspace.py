"""Cross-route regressions. All writes use a fresh, isolated database."""
from dataclasses import replace
from datetime import date
import logging

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.assistant.llm import GroundedLLMResponse
from app.assistant.service import AssistantService
from app.assistant.rag import RetrievedChunk
from app.core.config import get_settings
from app.core.exceptions import ApplicationError
from app.core.logging import configure_logging
from app.database.base import Base
from app.database.session import get_db
from app.forecasting.engine import ForecastPoint, ForecastResult
from app.main import app
from app.models import Skill
from app.providers.adzuna import AdzunaClient
from app.providers.base import ProviderJob
from app.repositories.jobs import upsert_provider_jobs
from app.routers import health
from app.routers.v1 import assistant
from app.services.forecasting import persist_forecasts
from app.services.skills import extract_and_persist_job_skills


class Guide:
    retrieval_mode = "keyword"
    def retrieve(self, query, top_k):
        return [RetrievedChunk("guide", "career_document", "Local guide", "Prepare a portfolio.", 0)]


class OfflineLLM:
    def generate(self, **kwargs):
        raise ApplicationError(502, "gemini_request_failed", "Offline")


@pytest.fixture
def workspace(monkeypatch):
    for name in ("ADZUNA_API_ENABLED", "JSEARCH_API_ENABLED", "JOB_COLLECTION_ENABLED"):
        monkeypatch.setenv(name, "false")
    monkeypatch.setenv("DEMO_DATA_ENABLED", "true")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-token-key-longer-than-32-bytes")
    get_settings.cache_clear()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(engine, expire_on_commit=False, autoflush=False)

    def override():
        with db() as session:
            yield session

    app.dependency_overrides[get_db] = override
    monkeypatch.setattr(health, "engine", engine)
    monkeypatch.setattr(assistant, "get_assistant_service", lambda: AssistantService(rag=Guide(), llm=OfflineLLM()))
    try:
        with TestClient(app) as client:
            yield client, db
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        engine.dispose()


def account(client, email="review@example.com"):
    result = client.post("/api/v1/auth/register", json={
        "full_name": "Example", "password": "example-password-1", "email": email
    })
    assert result.status_code == 201
    return {"Authorization": "Bearer " + result.json()["access_token"]}


def test_feed_requires_workflow_and_preserves_jobs_and_bookmarks(workspace):
    from app.routers.v1.feed import verify_workflow

    client, db = workspace
    auth = account(client)
    path = "/api/v1/feed/refresh"
    item = {"job": {"source": "greenhouse", "source_job_id": "example:456",
                    "country_code": "IN", "title": "Python developer",
                    "company_name": "An employer", "posted_at": "2025-11-02T12:00:00Z",
                    "source_url": "https://example.com/jobs/456"}, "skills": {"Python": 0.92}}
    payload = {"items": [item], "boards": {"example": 1}}
    assert client.post(path, json=payload).status_code == 403
    assert client.post(path, json=payload, headers=auth).status_code == 403
    app.dependency_overrides[verify_workflow] = lambda: None
    assert client.post(path, json=payload).json()["changed"] == 1
    job = client.get("/api/v1/jobs/library?recently_seen=true").json()["jobs"][0]
    saved = "/api/v1/jobs/saved"
    assert client.put(saved + "/" + job["id"], headers=auth).is_success
    assert client.post(path, json=payload).json()["changed"] == 0
    item["skills"] = {"SQL": 0.9}
    assert client.post(path, json=payload).json()["changed"] == 1
    assert client.get(saved, headers=auth).json()[0]["id"] == job["id"]
    assert client.get("/api/v1/jobs/library?skill=Python").json()["total_results"] == 0
    assert client.get("/api/v1/jobs/library?skill=SQL").json()["total_results"] == 1
    item["job"]["source"] = "adzuna"
    assert client.post(path, json=payload).status_code == 422
    assert client.get("/api/v1/jobs/library").json()["total_results"] == 1


def test_growth_only_compares_same_boards_seven_days_apart(workspace):
    from app.models.entities import BoardObservation

    client, db = workspace
    path = "/api/v1/analytics/overview"
    with db.begin() as session:
        for day, board, value in [(1, "A", 10), (1, "B", 5), (7, "A", 80), (8, "A", 12), (8, "C", 45)]:
            session.add(BoardObservation(day=date(2026, 2, day), board=board, listings=value))
    response = client.get(path).json()
    assert response["growth_boards"] == 1 and response["job_growth_percent"] == 20
    assert response["growth_previous"] == 10 and response["growth_current"] == 12
    assert client.get(path + "?role=Engineer").json()["job_growth_percent"] is None


def test_growth_keeps_the_last_matching_week_until_a_new_pair_is_ready(workspace):
    from app.models.entities import BoardObservation

    client, db = workspace
    path = "/api/v1/analytics/overview"
    with db.begin() as session:
        for day, board, value in [(19, "A", 9), (19, "B", 1), (26, "A", 8), (26, "B", 0), (27, "A", 12)]:
            session.add(BoardObservation(day=date(2026, 12, day), board=board, listings=value))
    result = client.get(path).json()
    assert result["growth_as_of"] == "2026-12-26"
    assert result["growth_boards"] == 2
    assert result["job_growth_percent"] == -20

    with db.begin() as session:
        session.add(BoardObservation(day=date(2027, 1, 2), board="A", listings=10))
    result = client.get(path).json()
    assert result["growth_as_of"] == "2027-01-02"
    assert result["growth_boards"] == 1
    assert result["job_growth_percent"] == 25


def test_production_live_search_honours_shared_quota_and_never_stores_results(workspace, monkeypatch):
    from app.providers.base import ProviderSearchPage
    from app.routers.v1 import jobs

    client, db = workspace
    auth = account(client)
    settings = get_settings()
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "jsearch_api_enabled", True)
    monkeypatch.setattr(settings, "jsearch_persistence_allowed", False)
    monkeypatch.setattr(settings, "jsearch_daily_budget", 1)
    calls = []

    class Provider:
        source_name = "jsearch"
        def search(self, **kwargs):
            calls.append(kwargs)
            item = ProviderJob(source="jsearch", source_job_id="js1", title="Engineer", country_code="IN")
            return ProviderSearchPage(source="jsearch", page=1, page_size=10, total_results=1, jobs=[item])

    monkeypatch.setattr(jobs, "get_job_provider", lambda settings: Provider())
    path = "/api/v1/jobs?title=developer"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=auth).json()["persisted"] is False
    assert client.get(path, headers=auth).status_code == 429
    assert len(calls) == 1 and client.get("/api/v1/jobs/library").json()["total_results"] == 0


def seed(db):
    jobs = [
        ProviderJob(source="fixture", source_job_id=str(i), title="Python Engineer",
                    description="SQL Docker Python", company_name="Example Ltd",
                    country_code="gb", location="Leeds", description_is_snippet=i == 0,
                    posted_at="2026-11-02T12:00:00Z", salary_min=salary,
                    salary_currency=currency, salary_period=period, salary_is_predicted=predicted)
        for i, (salary, currency, period, predicted) in enumerate([
            (50000, "GBP", "year", False), (70000, "GBP", "year", False),
            (25, "GBP", "hour", False), (120000, "USD", "year", True)
        ])
    ]
    with db() as session:
        rows = upsert_provider_jobs(session, jobs)
        for job in rows:
            extract_and_persist_job_skills(session, job.id)
        return str(rows[0].id)


def test_profile_skill_aliases_and_ingestion_share_identity(workspace):
    client, db = workspace
    auth = account(client)
    path = "/api/v1/auth/me/profile"
    for _ in range(2):
        response = client.put(path, headers=auth, json={"skills": ["C++", "cpp", "C#", "python", "PYTHON"]})
        assert response.status_code == 200
        assert response.json()["skills"] == ["C#", "C++", "Python"]
    job = seed(db)
    mentions = client.get(f"/api/v1/jobs/{job}/skills").json()
    assert [item["canonical_name"] for item in mentions] == ["Python"]
    assert mentions[0]["extraction_method"] == "title_only"
    gap = client.post("/api/v1/skills/gap", headers=auth, json={"target_role": "Engineer"})
    assert gap.json()["matched_skills"] == ["Python"]
    assert client.put(path, headers=auth, json={"skills": ["C#"]}).json()["skills"] == ["C#"]


def test_private_bookmarks_and_library_search(workspace):
    client, db = workspace
    job = seed(db)
    for term in ("SQL", "Example Ltd", "Python"):
        page = client.get("/api/v1/jobs/library", params={"q": term, "location": "Leeds", "page_size": 2}).json()
        assert len(page["jobs"]) == 2
        assert page["total_results"] == (3 if term == "SQL" else 4)
    assert client.get("/api/v1/jobs/library?skill=SQL").json()["total_results"] == 3
    root = "/api/v1/jobs/saved"
    path = f"{root}/{job}"
    assert client.get(root).status_code == 401
    alice = account(client)
    bob = account(client, "other@example.com")
    for _ in range(2):
        assert client.put(path, headers=alice).status_code == 200
    assert client.get(root, headers=bob).json() == []
    assert client.delete(path, headers=bob).status_code == 204
    assert [row["id"] for row in client.get(root, headers=alice).json()] == [job]
    assert client.delete(path, headers=alice).status_code == 204
    assert client.get(root, headers=alice).json() == []


def test_password_update_revokes_refresh_sessions(workspace):
    client, _ = workspace
    auth = account(client)
    path = "/api/v1/auth/me/password"
    payload = {"current_password": "wrong", "new_password": "a-different-password"}
    assert client.put(path, headers=auth, json=payload).status_code == 400
    cookie = client.cookies.get("talenttrend_refresh")
    payload["current_password"] = "example-password-1"
    assert client.put(path, headers=auth, json=payload).status_code == 204
    client.cookies.set("talenttrend_refresh", cookie)
    assert client.post("/api/v1/auth/refresh").status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "review@example.com", "password": payload["new_password"]}).status_code == 200


def test_all_read_operations_and_salary_units(workspace):
    client, db = workspace
    job_id = seed(db)
    auth = account(client)
    session_id = client.post("/api/v1/assistant/sessions", headers=auth, json={}).json()["id"]
    skill_id = client.get("/api/v1/skills").json()[0]["skill_id"]
    paths = client.get("/openapi.json").json()["paths"]
    for template, operations in paths.items():
        if "get" not in operations:
            continue
        path = template.format(job_id=job_id, skill_id=skill_id, session_id=session_id)
        response = client.get(path, headers=auth)
        assert response.status_code == 200, path
    summary = client.get("/api/v1/analytics/salaries").json()["verified_summary"]
    assert summary["currency"] == "GBP" and summary["salary_period"] == "year"
    assert summary["average_salary"] == 60000 and summary["valid_salary_records"] == 2
    assert client.get("/api/v1/analytics/trends?interval=daily").json()["breakdown"] == [
        {"period":"2026-11-02", "count":4, "companies":1, "locations":1, "skills":3}
    ]
    forecast = client.get(f"/api/v1/forecasts/skills/{skill_id}").json()
    assert forecast["observations"] == len(forecast["historical"]) == 1


def test_greetings_for_guests_and_signed_in_users(workspace):
    client, db = workspace
    root = "/api/v1/assistant"
    public = root + "/public/messages"
    for message in ("Hi", "HELLO there!", "Hey 👋", "Good morning", "👋"):
        reply = client.post(public, json={"content": message}).json()
        assert reply["intent"] == "greeting"
        assert reply["answer"].startswith("Hi!")
        assert reply["model_name"] is None and reply["citations"] == []
    assert client.post(public, json={"content": "What can you do?"}).json()["intent"] == "help"
    assert client.post(public, json={"content": "Thanks!"}).json()["intent"] == "thanks"

    auth = account(client)
    chat_id = client.post(root + "/sessions", headers=auth, json={}).json()["id"]
    path = f"{root}/sessions/{chat_id}/messages"
    answer = client.post(path, headers=auth, json={"content": "Hi"}).json()["assistant_message"]
    assert answer["content"].startswith("Hi!")
    assert answer["model_name"] is None and answer["citations"] == []
    history = client.get(path, headers=auth).json()
    assert [row["content"] for row in history] == ["Hi", answer["content"]]

    seed(db)
    question = "Hi, which skills are in demand for Python engineers?"
    market = client.post(public, json={"content": question}).json()
    assert market["intent"] == "market_skills"
    assert "4 matching" in market["answer"] and market["citations"]


def test_chat_falls_back_to_cited_evidence_and_preserves_history(workspace):
    client, db = workspace
    seed(db)
    auth = account(client)
    root = "/api/v1/assistant"
    session_id = client.post(root + "/sessions", headers=auth, json={}).json()["id"]
    path = root + "/sessions/" + session_id + "/messages"
    sent = client.post(path, headers=auth, json={"content": "How can I build my portfolio?"})
    answer = sent.json()["assistant_message"]
    assert answer["model_name"] is None and answer["citations"][0]["source_id"] == "guide"
    assert "portfolio" in answer["content"]
    assert len(client.get(path, headers=auth).json()) == 2
    assert client.post(path, headers=auth, json={"content": "  "}).status_code == 422
    response = client.post(root + "/public/messages", json={"content":"Which skills are in demand for Python engineers?"})
    assert "Python" in response.json()["answer"] and "4 matching" in response.json()["answer"]


@pytest.mark.parametrize("question", [
    "in which skills should i work",
    "What skills should I work on?",
    "Which skills should I learn to become a Python engineer?",
    "In which skills should I focus for Python engineers in Leeds?",
    "What should I learn next?",
])
def test_guest_skill_advice_uses_verified_demand(workspace, question):
    client, db = workspace
    seed(db)
    result = client.post("/api/v1/assistant/public/messages", json={"content": question}).json()
    assert result["intent"] == "skill_advice"
    assert "start with Python" in result["answer"]
    assert "CSV" in result["answer"] and "Python — 4 listings" in result["answer"]
    assert result["citations"][0]["source_id"] == "analytics/skills"
    assert result["model_name"] is None


def test_advice_respects_explicit_location_without_inventing_a_match(workspace):
    client, db = workspace
    seed(db)
    path = "/api/v1/assistant/public/messages"
    result = client.post(path, json={"content": "In which skills should I work in Boston?"}).json()
    assert not result["citations"] and "couldn't find skill mentions" in result["answer"]
    assert "Python" not in result["answer"]


def test_advice_uses_saved_role_and_skills_but_explicit_role_wins(workspace):
    client, db = workspace
    seed(db)
    auth = account(client)
    profile = "/api/v1/auth/me/profile"
    saved = {"target_role": "Python Engineer", "skills": ["Python"]}
    assert client.put(profile, headers=auth, json=saved).status_code == 200
    root = "/api/v1/assistant/sessions"
    chat_id = client.post(root, headers=auth, json={}).json()["id"]

    def ask(content):
        reply = client.post(f"{root}/{chat_id}/messages", headers=auth, json={"content": content})
        return reply.json()["assistant_message"]["content"]

    advice = ask("in which skills should i work")
    assert "for Python Engineer" in advice and "start with Docker" in advice
    assert "Python —" not in advice and "SQL — 3 listings" in advice
    assert "couldn't find" in ask("Which skills should I learn for a designer role?")
    saved["skills"] = ["Python", "SQL", "Docker"]
    assert client.put(profile, headers=auth, json=saved).status_code == 200
    assert "already lists all" in ask("Which skills should I focus on?")
    saved = {"target_role": "Designer", "skills": []}
    assert client.put(profile, headers=auth, json=saved).status_code == 200
    broader = ask("in which skills should i work")
    assert "wider market" in broader and "Python — 4 listings" in broader
    assert "couldn't find" in ask("Which skills should I focus on in Boston?")


def test_gemini_advice_includes_exercise_and_filters_saved_skills(workspace, monkeypatch):
    client, db = workspace
    seed(db)
    prompt = {}

    class RecordingLLM:
        def generate(self, **kwargs):
            prompt.update(kwargs)
            return GroundedLLMResponse(text="Start with SQL.", model_name="test")

    service = AssistantService(rag=Guide(), llm=RecordingLLM())
    monkeypatch.setattr(assistant, "get_assistant_service", lambda: service)
    auth = account(client)
    saved = {"target_role": "Python Engineer", "skills": ["Python", "Docker"]}
    assert client.put("/api/v1/auth/me/profile", headers=auth, json=saved).status_code == 200
    root = "/api/v1/assistant/sessions"
    chat_id = client.post(root, headers=auth, json={}).json()["id"]
    reply = client.post(f"{root}/{chat_id}/messages", headers=auth, json={"content": "in which skills should i work"})
    assert reply.json()["assistant_message"]["content"] == "Start with SQL."
    context = prompt["evidence_context"]
    assert '"skill": "SQL"' in context and "Join two tables" in context
    assert '"skill": "Python"' not in context and '"skill": "Docker"' not in context


def test_shorter_forecast_does_not_inherit_prior_run(workspace):
    client, db = workspace
    with db() as s:
        skill = Skill(canonical_name="Python", slug="python", aliases=[])
        s.add(skill)
        s.flush()
        cutoff = date(2026, 6, 1)
        batch = ForecastResult("forecasted","monthly",24,24,date(2024,7,1),cutoff,24,cutoff,
                               "test","old",None,(),None,False,tuple(
                                   ForecastPoint(date(2026,m,1),m) for m in (7,8,9)
                               ),"test")
        persist_forecasts(s, skill, batch)
        persist_forecasts(s, skill, replace(batch,selected_model_version="new",
                          forecasts=(ForecastPoint(date(2026,7,1),42),)))
        from app.services.forecasting import get_stored_forecasts
        _, _, stored = get_stored_forecasts(s, skill.id, frequency="monthly")
        assert [(r.model_version, r.target_period, r.predicted_demand) for r in stored] == [
            ("new", date(2026, 7, 1), 42)
        ]
        # The database still contains the correct run, but its training history is unavailable.
        result = client.get(f"/api/v1/forecasts/skills/{skill.id}").json()
        assert result["status"] == "insufficient_history"
        assert result["forecast"] == []


def test_http_logs_omit_provider_credentials(caplog):
    caplog.set_level(logging.INFO)
    configure_logging()
    with AdzunaClient(app_id="dummy-app-id",api_key="dummy-api-key",
                      transport=httpx.MockTransport(lambda r: httpx.Response(200,json={"results":[]}))) as provider:
        provider.search(country="gb", title="Test", keywords=None, location=None, page=1,page_size=5)
    assert "dummy-app-id" not in caplog.text
    assert "dummy-api-key" not in caplog.text


def test_assistant_scopes_location_and_uses_forecast_history(workspace):
    client, db = workspace
    seed(db)
    path = "/api/v1/assistant/public/messages"
    result = client.post(path, json={"content": "Which skills are in demand in Leeds?"}).json()
    assert "4 matching" in result["answer"]
    result = client.post(path, json={"content": "Which skills are in demand in Boston?"}).json()
    assert not result["citations"]
    result = client.post(path, json={"content": "Forecast demand for Python"}).json()
    assert "1 monthly" in result["answer"] and "No trained" in result["answer"]
    assert result["citations"][0]["source_id"].startswith("forecasts/skills/")


def test_library_exact_location_dates_and_literal_wildcards(workspace):
    client, db = workspace
    seed(db)
    library = "/api/v1/jobs/library"
    assert client.get(library, params={"location":"Lee","exact_location":True}).json()["total_results"] == 0
    assert client.get(library, params={"location":"Lee"}).json()["total_results"] == 4
    assert client.get(library, params={"start_date":"2026-11-03"}).json()["total_results"] == 0
    assert client.get(library, params={"end_date":"2026-11-02"}).json()["total_results"] == 4
    assert client.get("/api/v1/analytics/overview",params={"role":"%"}).json()["total_jobs"] == 0


def test_rag_when_model_missing_uses_cited_keyword_matches(tmp_path, monkeypatch):
    from app.assistant.rag import RAGDocument, RAGService
    rag = RAGService(index_directory=tmp_path)

    def unavailable():
        raise OSError("offline")

    monkeypatch.setattr(rag, "_get_embedder", unavailable)
    rag.ingest([RAGDocument("sample", "guide", "Guide", "Practise a technical interview.")])
    assert rag.retrieval_mode == "keyword"
    assert rag.retrieve("interview")[0].source_id == "sample"
    assert rag.retrieve("unrelated") == []


def test_evidence_import_drilldown_and_safety(workspace, monkeypatch):
    from sqlalchemy import select
    import base64
    import numpy as np
    from datetime import UTC, datetime, timedelta
    from app.services.refresh import FeedBatch, store_refresh
    from app.models import Job
    from app.services.retrieval import closest

    client, db = workspace
    day = datetime.now(UTC) - timedelta(days=4)
    vec = np.zeros(384, dtype="<f4")
    vec[1] = 1
    item = {"job": {"source": "greenhouse", "source_job_id": "one:456", "country_code": "IN",
                    "title": "Junior Python developer", "company_name": "An employer",
                    "metadata": {"board": "one", "workplace": "hybrid"}, "location": "Gurugram",
                    "posted_at": day, "description": "Use Python and SQL", "employment_type": "FullTime",
                    "salary_min": 400000, "salary_max": 600000, "salary_currency": "INR", "salary_period": "year",
                    "salary_is_predicted": False, "source_url": "https://example.com/jobs/456"},
            "skills": {"Python": 0.92, "SQL": 1}, "embedding": base64.b64encode(vec.tobytes()).decode()}
    with db.begin() as session:
        assert store_refresh(session, FeedBatch(items=[item]), day) == 1
        copy = dict(item, job=dict(item["job"], source="lever", source_job_id="two:1"))
        assert store_refresh(session, FeedBatch(items=[copy]), day) == 0
    monkeypatch.setattr(Guide, "_encode", lambda self, texts: [vec], raising=False)
    with db() as session:
        assert closest(session, Guide(), "developer", set(session.scalars(select(Job.id)))) == [session.scalar(select(Job.id))]
    path = "/api/v1/jobs/library"
    params = dict(q="Entry-level Python developer jobs in Gurgaon.", skill="SQL",
                  salary_min=500000, work_mode="hybrid", job_type="full-time", semantic=True)
    result = client.get(path, params=params).json()
    assert result["total_results"] == 1
    assert result["interpreted"] == ["developer", "Gurugram", "entry", "Python"]
    assert client.get(path, params=dict(q="remote Python jobs", semantic=True)).json()["total_results"] == 0
    assert client.get(path, params=dict(params, salary_min=610000)).json()["total_results"] == 0
    assert client.get(path, params=dict(params, skill="Java")).json()["total_results"] == 0
    for dimension in ["role", "company", "location", "experience", "skill"]:
        pay = client.get("/api/v1/analytics/salaries/compare", params=dict(dimension=dimension)).json()
        assert pay[0]["median"] == 500000
    for offset, state, expected in [(1, "complete", "unverified"), (2, "failed", "unverified"), (3, "complete", "removed")]:
        now = day + timedelta(days=offset)
        with db.begin() as session:
            batch = FeedBatch(items=[], started_at=datetime.now(UTC), checks=[
                dict(source="greenhouse", board="one", status=state, listings=0)])
            store_refresh(session, batch.model_copy(update={"started_at": now}), now)
        assert client.get(path).json()["jobs"][0]["availability"] == expected
    with db.begin() as session:
        assert store_refresh(session, FeedBatch(items=[item]), datetime.now(UTC)) == 0
    assert client.get(path).json()["jobs"][0]["availability"] == "active"
    assert client.get("/api/v1/analytics/data-sources").json()["indexed_jobs"] == 1
    answer = client.post("/api/v1/assistant/public/messages", json={"content": "Python jobs in Gurgaon"}).json()
    assert any(c["source_type"] == "job_listing" for c in answer["citations"])
    assert "1 recently seen" in answer["answer"]
    preview = client.post("/api/v1/skills/gap/preview", json={"target_role": "developer", "existing_skills": ["Python"]})
    assert preview.json()["matched_skills"] == ["Python"]


def test_archive_dates_stay_out_of_trends_and_skill_shares(workspace):
    from sqlalchemy import select
    from datetime import datetime, UTC
    from app.models import Job
    from app.services.refresh import FeedBatch, store_refresh
    client, db = workspace
    items = [dict(job=dict(source=source, title=f"Role {i}", source_job_id=str(i), country_code="IN",
                           posted_at="2026-01-05T01:00:00Z", source_url=f"https://example.org/jobs/{i}"),
                  skills={"Python": 1} if i != 1 else {})
             for i, source in enumerate(["greenhouse", "ashby", "youth4work", "lever"])]
    with db.begin() as session:
        store_refresh(session, FeedBatch(items=items), datetime.now(UTC))
        skill = session.scalar(select(Skill.id))
        assert len(session.scalars(select(Job)).all()) == 4
    trends = client.get("/api/v1/analytics/trends").json()
    assert trends["excluded_dates"] == 2 and trends["series"][0]["count"] == 2
    for freq in ("monthly", "weekly"):
        forecast = client.get(f"/api/v1/forecasts/skills/{skill}?frequency={freq}").json()
        assert forecast["historical"][0]["share_percent"] == 50 and forecast["eligible_periods"] == 0
        assert not forecast["forecast"]


def test_partial_board_invalidates_comparability_and_gaps_reset_training(workspace):
    from datetime import datetime, UTC, timedelta
    from app.services.evidence import coverage, panel_days
    from app.models.entities import FeedCheck
    from app.services.forecasting import training_window, DemandObservation
    import pandas as pd
    _, db = workspace
    today = datetime.now(UTC).date()
    with db.begin() as session:
        for day in [today - timedelta(days=1), today - timedelta(days=2)]:
            for name in ["first", "second"]:
                interrupted = day == today - timedelta(days=1) and name == "second"
                session.add(FeedCheck(day=day, board=name, source="greenhouse",
                                      checked_at=datetime.now(UTC), listings=11,
                                      status="partial" if interrupted else "complete"))
    with db() as session:
        start, end = today - timedelta(days=2), today - timedelta(days=1)
        assert not coverage(panel_days(session, start, end), start, end)
    periods = [pd.Period(today, freq="M") - n for n in (4, 3, 1, 0)]
    records = [DemandObservation(p.start_time.date(), 8, 55, "a") for p in periods]
    assert training_window(records, "monthly") == [records[2]]

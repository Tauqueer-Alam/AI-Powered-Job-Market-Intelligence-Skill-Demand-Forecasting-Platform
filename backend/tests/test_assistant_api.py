from collections.abc import Generator
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.assistant.llm import GroundedLLMResponse
from app.assistant.rag import RAGDocument, RAGService, RetrievedChunk
from app.assistant.service import AssistantService
from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models import Company, Job, JobSkill, Skill, User, UserProfile, ChatSession


@pytest.fixture
def assistant_client(monkeypatch: pytest.MonkeyPatch, tmp_path) -> Generator[TestClient, None, None]:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("JWT_SECRET_KEY", "stage-eight-test-signing-key-with-32-bytes")
    get_settings.cache_clear()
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
    app.state.assistant_test_sessionmaker = test_session

    with test_session() as session:
        user = User(
            email="assistant@example.test",
            password_hash=hash_password("test-password-123"),
            role="user",
            profile=UserProfile(full_name="Assistant Learner"),
        )
        other = User(
            email="other@example.test",
            password_hash=hash_password("test-password-123"),
            role="user",
            profile=UserProfile(full_name="Other Learner"),
        )
        session.add_all([user, other])
        session.flush()

        company = Company(name="Evidence Co", normalized_name="evidence co")
        python = Skill(canonical_name="Python", slug="python", category="Programming Languages", aliases=[])
        fastapi = Skill(canonical_name="FastAPI", slug="fastapi", category="Backend Development", aliases=[])
        postgres = Skill(canonical_name="PostgreSQL", slug="postgresql", category="Databases", aliases=[])
        session.add_all([company, python, fastapi, postgres])
        session.flush()

        for index, title in enumerate(("Python Developer", "Python Developer", "Python Developer")):
            job = Job(
                company_id=company.id,
                source="assistant-test",
                source_job_id=f"assistant-job-{index}",
                dedupe_hash=f"assistant-job-{index}".ljust(64, "0"),
                title=title,
                description="Python, FastAPI and PostgreSQL backend work.",
                description_is_snippet=False,
                location="Toronto, CA",
                country_code="CA",
            )
            session.add(job)
            session.flush()
            for skill in (python, fastapi, postgres):
                session.add(JobSkill(
                    job_id=job.id,
                    skill_id=skill.id,
                    confidence=Decimal("1.000"),
                    extraction_method="test_fixture",
                    extractor_version="test-v1",
                ))
        session.commit()
        app.state.assistant_test_user_id = user.id
        app.state.assistant_test_other_id = other.id

    class StubRAG:
        def retrieve(self, query: str, top_k: int = 5):
            return [RetrievedChunk(
                source_id="career-document:career.md",
                source_type="career_document",
                title="career.md",
                text="Build practical projects after learning role fundamentals.",
                chunk_index=0,
            )]

    class StubLLM:
        model_name = "test-grounded-model"

        def generate(self, *, system_instructions: str, evidence_context: str, user_question: str):
            assert "VERIFIED JSON" in evidence_context
            assert "career-document:career.md" in evidence_context
            return GroundedLLMResponse(
                text="Python is supported by verified records; build FastAPI and PostgreSQL projects.",
                model_name="test-grounded-model",
            )

    app.state.assistant_test_service = AssistantService(rag=StubRAG(), llm=StubLLM())

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()
    del app.state.assistant_test_sessionmaker
    del app.state.assistant_test_user_id
    del app.state.assistant_test_other_id
    del app.state.assistant_test_service
    engine.dispose()
    get_settings.cache_clear()


def auth_header(analysis_client: TestClient, user_id) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(str(user_id))}"}


def test_assistant_session_and_message_history_are_owner_scoped(assistant_client: TestClient) -> None:
    from app.routers.v1 import assistant as assistant_router

    user_id = assistant_client.app.state.assistant_test_user_id
    other_id = assistant_client.app.state.assistant_test_other_id
    headers = auth_header(assistant_client, user_id)

    created = assistant_client.post(
        "/api/v1/assistant/sessions",
        headers=headers,
        json={"title": "Python career plan"},
    )
    assert created.status_code == 201, created.text
    session_id = created.json()["id"]

    listed = assistant_client.get("/api/v1/assistant/sessions", headers=headers)
    assert [item["id"] for item in listed.json()] == [session_id]

    other_headers = auth_header(assistant_client, other_id)
    inaccessible = assistant_client.get(
        f"/api/v1/assistant/sessions/{session_id}/messages",
        headers=other_headers,
    )
    assert inaccessible.status_code == 404

    original = assistant_router.get_assistant_service
    assistant_router.get_assistant_service = lambda: assistant_client.app.state.assistant_test_service
    try:
        sent = assistant_client.post(
            f"/api/v1/assistant/sessions/{session_id}/messages",
            headers=headers,
            json={"content": "Which skills are most demanded for Python developers?"},
        )
    finally:
        assistant_router.get_assistant_service = original

    assert sent.status_code == 200, sent.text
    body = sent.json()
    assert body["assistant_message"]["role"] == "assistant"
    assert body["assistant_message"]["model_name"] == "test-grounded-model"
    assert body["assistant_message"]["citations"]

    history = assistant_client.get(
        f"/api/v1/assistant/sessions/{session_id}/messages",
        headers=headers,
    )
    assert history.status_code == 200
    assert [message["role"] for message in history.json()] == ["user", "assistant"]


def test_assistant_does_not_generate_without_verified_evidence(assistant_client: TestClient) -> None:
    user_id = assistant_client.app.state.assistant_test_user_id
    headers = auth_header(assistant_client, user_id)
    created = assistant_client.post("/api/v1/assistant/sessions", headers=headers, json={"title": "No evidence"})
    session_id = created.json()["id"]

    class EmptyRAG:
        def retrieve(self, query: str, top_k: int = 5):
            return []

    empty_engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(empty_engine)
    with Session(empty_engine) as session:
        user = User(
            email="empty-assistant@example.test",
            password_hash=hash_password("test-password-123"),
            role="user",
            profile=UserProfile(full_name="Empty Learner"),
        )
        session.add(user)
        session.flush()
        chat_session = ChatSession(user_id=user.id, title="Empty evidence")
        session.add(chat_session)
        session.commit()
        class UnexpectedLLM:
            model_name = "should-not-run"

            def generate(self, **kwargs):
                raise AssertionError("LLM must not run without verified evidence")

        service = AssistantService(rag=EmptyRAG(), llm=UnexpectedLLM())
        response = service.send_message(
            session,
            user=user,
            chat_session_id=chat_session.id,
            content="Compare unknown imaginary roles.",
        )
    empty_engine.dispose()

    assert "verified market or document data" in response.assistant_message.content.casefold()
    assert response.assistant_message.citations == []


def test_rag_ingestion_chunks_documents_and_retrieval_has_citations(tmp_path) -> None:
    class FakeEmbedder:
        def encode(self, texts, **kwargs):
            import numpy as np

            vectors = []
            for text in texts:
                seed = sum(ord(char) for char in text) % 97
                vectors.append([float(seed), float(97 - seed)])
            return np.asarray(vectors, dtype="float32")

    rag = RAGService(index_directory=tmp_path)
    rag._embedder = FakeEmbedder()
    count = rag.ingest([
        RAGDocument(
            source_id="career:ai-engineer",
            source_type="career_document",
            title="AI Engineer",
            text=("Learn Python and Machine Learning. " * 40),
        )
    ], replace=True)

    assert count >= 1
    retrieved = rag.retrieve("Python and Machine Learning", top_k=3)
    assert retrieved
    assert all(chunk.source_id == "career:ai-engineer" for chunk in retrieved)
    assert (tmp_path / "index.faiss").exists()
    assert (tmp_path / "metadata.json").exists()

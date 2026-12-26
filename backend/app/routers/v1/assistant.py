import logging
from hashlib import sha256
from pathlib import Path
from threading import Lock
from functools import lru_cache
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from app.providers.limits import check_burst
from sqlalchemy.orm import Session

from app.assistant.llm import GeminiLLMService
from app.assistant.document_ingestion import ingest_career_documents
from app.assistant.rag import RAGService
from app.assistant.schemas import (
    ChatMessageCreate,
    ChatMessageRead,
    ChatMessageResponse,
    ChatSessionCreate,
    ChatSessionRead,
)
from app.assistant.service import AssistantService
from app.assistant.sessions import create_session, list_messages, list_sessions
from app.core.config import get_settings
from app.core.exceptions import ApplicationError
from app.database.session import get_db
from app.models import User
from app.routers.deps import get_current_user

router = APIRouter(tags=["assistant"])
logger = logging.getLogger(__name__)


_initialization_lock = Lock()


def get_assistant_service():
    with _initialization_lock:
        return _build_service()


@lru_cache(maxsize=1)
def _build_service() -> AssistantService:
    settings = get_settings()
    root = Path(settings.rag_career_knowledge_directory)
    fingerprint = sha256()
    for file in sorted(root.rglob("*")):
        if file.is_file() and file.suffix.lower() in {".txt", ".md", ".json"}:
            fingerprint.update(file.relative_to(root).as_posix().encode())
            fingerprint.update(file.read_bytes())
    directory = Path(settings.rag_index_directory) / "career" / fingerprint.hexdigest()[:16]
    rag = RAGService(index_directory=directory, embedding_model=settings.rag_embedding_model)
    if not rag.ready:
        try:
            document_count = ingest_career_documents(
                rag,
                directory=settings.rag_career_knowledge_directory,
                replace=True,
            )
            logger.info("Initialized career RAG index documents=%s", document_count)
        except Exception as exc:
            logger.warning("Career RAG index initialization failed error=%s", type(exc).__name__)
    llm = None
    if settings.gemini_api_key:
        try:
            llm = GeminiLLMService(model_name=settings.gemini_model)
        except ApplicationError:
            llm = None
    return AssistantService(
        rag=rag,
        llm=llm,
        retrieval_top_k=settings.rag_retrieval_top_k,
    )


@router.get("/status")
def assistant_status() -> dict[str, object]:
    service = get_assistant_service()
    # Exercise the query encoder as well as the on-disk files. This also
    # warms the model while a visitor is composing the first question.
    matches = service.rag.retrieve("career planning", top_k=1)
    return {
        "retrieval": service.rag.retrieval_mode,
        "guide_match": bool(matches),
        "generation_configured": service.llm is not None,
    }


@router.post("/sessions", response_model=ChatSessionRead, status_code=201)
def create_chat_session(
    payload: ChatSessionCreate,
    session: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ChatSessionRead:
    chat_session = create_session(session, current_user, payload.title)
    return ChatSessionRead.model_validate(chat_session)


@router.get("/sessions", response_model=list[ChatSessionRead])
def list_chat_sessions(
    session: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ChatSessionRead]:
    return [ChatSessionRead.model_validate(item) for item in list_sessions(session, current_user)]


@router.get("/sessions/{session_id}/messages", response_model=list[ChatMessageRead])
def read_chat_messages(
    session_id: UUID,
    session: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ChatMessageRead]:
    messages = list_messages(session, current_user, session_id)
    return [ChatMessageRead.model_validate(message) for message in messages]


@router.post("/sessions/{session_id}/messages", response_model=ChatMessageResponse)
def send_chat_message(
    session_id: UUID,
    payload: ChatMessageCreate,
    session: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ChatMessageResponse:
    service = get_assistant_service()
    return service.send_message(
        session,
        user=current_user,
        chat_session_id=session_id,
        content=payload.content,
    )


@router.post("/public/messages")
def send_public_message(
    payload: ChatMessageCreate,
    request: Request,
    session: Session = Depends(get_db),
) -> dict[str, object]:
    if get_settings().environment == "production":
        check_burst("guest_chat", request.client.host if request.client else "unknown", 30)
    return get_assistant_service().answer_public(session, content=payload.content)

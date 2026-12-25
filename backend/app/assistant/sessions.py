from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ApplicationError
from app.models import ChatMessage, ChatSession, User


def create_session(session: Session, user: User, title: str | None) -> ChatSession:
    chat_session = ChatSession(user_id=user.id, title=title or "Career conversation")
    session.add(chat_session)
    session.commit()
    session.refresh(chat_session)
    return chat_session


def get_user_session(session: Session, user: User, session_id) -> ChatSession:
    chat_session = session.scalar(
        select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.user_id == user.id,
        )
    )
    if chat_session is None:
        raise ApplicationError(404, "chat_session_not_found", "Chat session was not found")
    return chat_session


def list_sessions(session: Session, user: User) -> list[ChatSession]:
    return list(
        session.scalars(
            select(ChatSession)
            .where(ChatSession.user_id == user.id)
            .order_by(ChatSession.updated_at.desc(), ChatSession.created_at.desc())
        )
    )


def list_messages(session: Session, user: User, session_id) -> list[ChatMessage]:
    chat_session = get_user_session(session, user, session_id)
    return list(
        session.scalars(
            select(ChatMessage)
            .where(ChatMessage.session_id == chat_session.id)
            .order_by(ChatMessage.created_at.asc(), ChatMessage.role.asc(), ChatMessage.id.asc())
        )
    )

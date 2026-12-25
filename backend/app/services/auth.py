from datetime import UTC, datetime, timedelta
import re
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.exceptions import ApplicationError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    hash_refresh_token,
    require_jwt_secret,
    verify_password,
)
from app.services.skills import ensure_skill
from app.nlp.taxonomy import resolve_skill
from app.models import User, UserProfile, UserSession, UserSkill
from app.schemas.common import RegisterRequest, UserProfileUpdate


def get_user_by_id(session: Session, user_id: UUID) -> User | None:
    return session.scalar(
        select(User)
        .options(selectinload(User.profile), selectinload(User.skills).selectinload(UserSkill.skill))
        .where(User.id == user_id)
    )


def register_user(session: Session, payload: RegisterRequest) -> User:
    require_jwt_secret()

    normalized_email = str(payload.email).strip().lower()
    existing = session.scalar(select(User.id).where(func.lower(User.email) == normalized_email))
    if existing is not None:
        raise ApplicationError(409, "email_already_registered", "An account with this email already exists")

    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password.get_secret_value()),
        profile=UserProfile(full_name=payload.full_name.strip()),
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise ApplicationError(409, "email_already_registered", "An account with this email already exists") from exc
    result = get_user_by_id(session, user.id)
    if result is None:
        raise RuntimeError("Registered user could not be reloaded")
    return result


def authenticate_user(session: Session, email: str, password: str) -> User:
    normalized_email = email.strip().lower()
    user = session.scalar(
        select(User)
        .options(selectinload(User.profile), selectinload(User.skills).selectinload(UserSkill.skill))
        .where(func.lower(User.email) == normalized_email)
    )
    if user is None or not verify_password(password, user.password_hash) or not user.is_active:
        raise ApplicationError(401, "invalid_credentials", "Email or password is incorrect")
    return user


def issue_tokens(session: Session, user: User) -> tuple[str, str, int]:
    settings = get_settings()
    access_token = create_access_token(str(user.id))
    refresh_token = create_refresh_token()
    session.add(
        UserSession(
            user_id=user.id,
            refresh_token_hash=hash_refresh_token(refresh_token),
            expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_days),
        )
    )
    session.commit()
    return access_token, refresh_token, settings.access_token_minutes * 60


def rotate_refresh_token(session: Session, token: str) -> tuple[User, str, str, int]:
    refresh_session = session.scalar(
        select(UserSession).where(UserSession.refresh_token_hash == hash_refresh_token(token)).with_for_update()
    )
    now = datetime.now(UTC)
    expires_at = refresh_session.expires_at if refresh_session is not None else None
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if (
        refresh_session is None
        or refresh_session.revoked_at is not None
        or expires_at is None
        or expires_at <= now
    ):
        raise ApplicationError(401, "invalid_refresh_token", "Refresh token is invalid or expired")

    user = get_user_by_id(session, refresh_session.user_id)
    if user is None or not user.is_active:
        refresh_session.revoked_at = now
        session.commit()
        raise ApplicationError(401, "invalid_refresh_token", "Refresh token is invalid or expired")

    refresh_session.revoked_at = now
    settings = get_settings()
    access_token = create_access_token(str(user.id))
    next_refresh_token = create_refresh_token()
    session.add(
        UserSession(
            user_id=user.id,
            refresh_token_hash=hash_refresh_token(next_refresh_token),
            expires_at=now + timedelta(days=settings.refresh_token_days),
        )
    )
    session.commit()
    return user, access_token, next_refresh_token, settings.access_token_minutes * 60


def revoke_refresh_token(session: Session, token: str | None) -> None:
    if not token:
        return
    refresh_session = session.scalar(
        select(UserSession).where(UserSession.refresh_token_hash == hash_refresh_token(token))
    )
    if refresh_session is not None and refresh_session.revoked_at is None:
        refresh_session.revoked_at = datetime.now(UTC)
        session.commit()


def _skill_slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")
    if not slug:
        raise ApplicationError(422, "invalid_skill", "Skill names must contain letters or numbers")
    return slug[:140]


def update_user_profile(session: Session, user: User, payload: UserProfileUpdate) -> User:
    if user.profile is None:
        user.profile = UserProfile(user_id=user.id)
    profile = user.profile

    changes = payload.model_dump(exclude_unset=True)
    requested_skills = changes.pop("skills", None)
    for field, value in changes.items():
        setattr(profile, field, value)

    if requested_skills is not None:
        normalized_skills = list(dict.fromkeys(skill.strip() for skill in requested_skills if skill.strip()))
        desired = set()
        for name in normalized_skills:
            if len(name) > 120:
                raise ApplicationError(422, "invalid_skill", "Each skill must be at most 120 characters")
            definition = resolve_skill(name)
            slug = definition.canonical_slug if definition else "custom-" + _skill_slug(name)[:120]
            desired.add(ensure_skill(session, name, slug))
        current = {link.skill_id: link for link in user.skills}
        for skill_id, link in current.items():
            if skill_id not in desired:
                user.skills.remove(link)
        for skill_id in desired.difference(current):
            user.skills.append(UserSkill(skill_id=skill_id))

    session.add(user)
    session.commit()
    result = get_user_by_id(session, user.id)
    if result is None:
        raise RuntimeError("Updated user could not be reloaded")
    return result

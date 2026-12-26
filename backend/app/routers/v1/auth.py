from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ApplicationError
from app.providers.limits import check_burst
from app.database.session import get_db
from app.models import User, UserSession
from sqlalchemy import update
from datetime import UTC, datetime
from app.core.security import hash_password, verify_password
from app.schemas.common import PasswordUpdate
from app.routers.deps import get_current_user
from app.schemas.common import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserProfileRead,
    UserProfileUpdate,
    UserRead,
)
from app.services.auth import (
    authenticate_user,
    issue_tokens,
    register_user,
    revoke_refresh_token,
    rotate_refresh_token,
    update_user_profile,
)

router = APIRouter(tags=["authentication"])
REFRESH_COOKIE = "talenttrend_refresh"


def set_refresh_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=token,
        max_age=settings.refresh_token_days * 24 * 60 * 60,
        httponly=True,
        secure=settings.environment.casefold() not in {"development", "dev", "test"},
        samesite="lax",
        path="/api/v1/auth",
    )


def clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=REFRESH_COOKIE,
        httponly=True,
        secure=settings.environment.casefold() not in {"development", "dev", "test"},
        samesite="lax",
        path="/api/v1/auth",
    )


def token_response(user: User, access_token: str, expires_in: int) -> TokenResponse:
    return TokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        user=UserRead.model_validate(user),
    )


@router.post("/register", response_model=TokenResponse, status_code=201)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_db),
) -> TokenResponse:
    if get_settings().environment == "production":
        check_burst("register", request.client.host if request.client else "unknown", 8)
    user = register_user(session, payload)
    access_token, refresh_token, expires_in = issue_tokens(session, user)
    set_refresh_cookie(response, refresh_token)
    return token_response(user, access_token, expires_in)


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_db),
) -> TokenResponse:
    if get_settings().environment == "production":
        check_burst("login", request.client.host if request.client else "unknown", 20)
    user = authenticate_user(session, str(payload.email), payload.password.get_secret_value())
    access_token, refresh_token, expires_in = issue_tokens(session, user)
    set_refresh_cookie(response, refresh_token)
    return token_response(user, access_token, expires_in)


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    request: Request,
    response: Response,
    session: Session = Depends(get_db),
) -> TokenResponse:
    refresh_token = request.cookies.get(REFRESH_COOKIE)
    if not refresh_token:
        raise ApplicationError(401, "invalid_refresh_token", "Refresh token cookie is required")
    user, access_token, next_refresh_token, expires_in = rotate_refresh_token(session, refresh_token)
    set_refresh_cookie(response, next_refresh_token)
    return token_response(user, access_token, expires_in)


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    response: Response,
    session: Session = Depends(get_db),
) -> Response:
    revoke_refresh_token(session, request.cookies.get(REFRESH_COOKIE))
    clear_refresh_cookie(response)
    response.status_code = 204
    return response


@router.get("/me", response_model=UserRead)
def current_user_profile(current_user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(current_user)


@router.get("/me/profile", response_model=UserProfileRead)
def read_profile(current_user: User = Depends(get_current_user)) -> UserProfileRead:
    profile = current_user.profile
    if profile is None:
        raise ApplicationError(404, "profile_not_found", "User profile was not found")
    return UserProfileRead(
        user_id=current_user.id,
        full_name=profile.full_name,
        education=profile.education,
        experience=profile.experience,
        location=profile.location,
        experience_level=profile.experience_level,
        target_role=profile.target_role,
        skills=sorted(link.skill.canonical_name for link in current_user.skills),
        career_interests=profile.career_interests,
        updated_at=profile.updated_at,
    )


@router.put("/me/profile", response_model=UserProfileRead)
def update_profile(
    payload: UserProfileUpdate,
    session: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UserProfileRead:
    user = update_user_profile(session, current_user, payload)
    profile = user.profile
    if profile is None:
        raise ApplicationError(500, "profile_update_failed", "User profile could not be loaded")
    return UserProfileRead(
        user_id=user.id,
        full_name=profile.full_name,
        education=profile.education,
        experience=profile.experience,
        location=profile.location,
        experience_level=profile.experience_level,
        target_role=profile.target_role,
        skills=sorted(link.skill.canonical_name for link in user.skills),
        career_interests=profile.career_interests,
        updated_at=profile.updated_at,
    )


@router.put("/me/password", status_code=204)
def change_password(
    payload: PasswordUpdate,
    response: Response,
    session: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    current = payload.current_password.get_secret_value()
    new = payload.new_password.get_secret_value()
    if not verify_password(current, current_user.password_hash):
        raise ApplicationError(400, "invalid_password", "Current password is incorrect")
    if current == new:
        raise ApplicationError(422, "same_password", "Choose a different password")
    current_user.password_hash = hash_password(new)
    session.execute(update(UserSession).where(
        UserSession.user_id == current_user.id, UserSession.revoked_at.is_(None)
    ).values(revoked_at=datetime.now(UTC)))
    session.commit()
    clear_refresh_cookie(response)
    response.status_code = 204
    return response

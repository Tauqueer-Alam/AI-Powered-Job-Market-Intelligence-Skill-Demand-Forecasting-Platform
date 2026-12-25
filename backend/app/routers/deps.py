from uuid import UUID

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exceptions import ApplicationError
from app.core.security import decode_access_token
from app.database.session import get_db
from app.models import User
from app.services.auth import get_user_by_id

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise ApplicationError(401, "not_authenticated", "Authentication is required")
    payload = decode_access_token(credentials.credentials)
    try:
        user_id = UUID(str(payload["sub"]))
    except (ValueError, KeyError) as exc:
        raise ApplicationError(401, "invalid_token", "Access token is invalid or expired") from exc

    user = get_user_by_id(session, user_id)
    if user is None or not user.is_active:
        raise ApplicationError(401, "invalid_token", "Access token is invalid or expired")
    return user

from datetime import UTC, datetime, timedelta
from hashlib import sha256
import secrets
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from pydantic import SecretStr

from app.core.config import get_settings
from app.core.exceptions import ApplicationError

password_hasher = PasswordHasher()


def require_jwt_secret() -> str:
    settings = get_settings()
    secret = settings.jwt_secret_key.get_secret_value() if settings.jwt_secret_key else ""
    if len(secret.encode("utf-8")) < 32:
        if settings.environment.casefold() in {"development", "dev", "test"}:
            secret = secrets.token_urlsafe(48)
            settings.jwt_secret_key = SecretStr(secret)
        else:
            raise ApplicationError(
                503,
                "auth_not_configured",
                "Authentication signing key must contain at least 32 bytes",
            )
    return secret


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def create_access_token(user_id: str) -> str:
    settings = get_settings()
    secret = require_jwt_secret()

    now = datetime.now(UTC)
    payload = {
        "sub": user_id,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
        "jti": str(uuid4()),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_access_token(token: str) -> dict[str, object]:
    secret = require_jwt_secret()
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            options={"require": ["exp", "iat", "sub", "jti", "type"]},
        )
    except jwt.InvalidTokenError as exc:
        raise ApplicationError(401, "invalid_token", "Access token is invalid or expired") from exc
    if payload.get("type") != "access" or not isinstance(payload.get("sub"), str):
        raise ApplicationError(401, "invalid_token", "Access token is invalid or expired")
    return payload


def create_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()

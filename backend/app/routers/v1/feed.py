"""Receive validated snapshots only from the designated main-branch workflow."""
from datetime import UTC, datetime
from functools import lru_cache

import jwt
from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.exceptions import ApplicationError
from app.database.session import get_db
from app.routers.deps import bearer_scheme
from app.services.refresh import FeedBatch, store_refresh

router = APIRouter(tags=["collection"])
ISSUER = "https://token.actions.githubusercontent.com"
REPO = "Tauqueer-Alam/AI-Powered-Job-Market-Intelligence-Skill-Demand-Forecasting-Platform"
WORKFLOW = REPO + "/.github/workflows/refresh-market.yml@refs/heads/main"


@lru_cache(maxsize=1)
def signing_keys():
    return jwt.PyJWKClient(ISSUER + "/.well-known/jwks", timeout=10)


def verify_workflow(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)):
    denied = ApplicationError(403, "feed_identity_required", "Only the scheduled feed workflow can publish.")
    if not credentials:
        raise denied
    token = credentials.credentials
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "RS256" or not header.get("kid"):
            raise denied
        key = signing_keys().get_signing_key_from_jwt(token)
        claims = jwt.decode(token, key.key, algorithms=["RS256"], audience="talenttrend-feed",
                            issuer=ISSUER, options={"require": ["exp", "iat", "nbf"]})
    except jwt.PyJWKClientConnectionError as exc:
        raise ApplicationError(503, "feed_keys_unavailable", "Cannot verify workflow at this time.") from exc
    except jwt.PyJWTError as exc:
        raise denied from exc
    if (claims.get("repository_id") != "1511623808" or claims.get("repository") != REPO
            or claims.get("ref") != "refs/heads/main" or claims.get("workflow_ref") != WORKFLOW
            or claims.get("event_name") not in {"schedule", "workflow_dispatch"}):
        raise denied


def _import(session, body):
    try:
        batch = FeedBatch.model_validate_json(body)
    except ValidationError as exc:
        raise ApplicationError(422, "invalid_feed", "Invalid listing data.") from exc
    changed = store_refresh(session, batch, datetime.now(UTC))
    session.commit()
    return {"checked": len(batch.items), "changed": changed, "boards": len(batch.boards)}


@router.post("/refresh", dependencies=[Depends(verify_workflow)], include_in_schema=False)
async def refresh(request: Request, session: Session = Depends(get_db)):
    body = bytearray()
    async for part in request.stream():
        if len(body) + len(part) > 8 * 1024 * 1024:
            raise ApplicationError(413, "large_feed", "Reduce batch size.")
        body.extend(part)
    return await run_in_threadpool(_import, session, body)

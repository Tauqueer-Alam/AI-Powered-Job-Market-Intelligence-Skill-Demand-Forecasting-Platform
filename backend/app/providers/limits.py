"""One quota per provider per process, shared across request-scoped clients."""
from collections import deque
from threading import Lock
from time import monotonic
from datetime import UTC, datetime

from sqlalchemy.orm import Session
from app.models.entities import DailyUsage
from app.repositories.jobs import _insert

from app.core.exceptions import ApplicationError

_lock = Lock()
_next_request: dict[str, float] = {}
_bursts: dict[tuple[str, str], deque[float]] = {}


def check_burst(route: str, client: str, maximum: int) -> None:
    """Bound expensive anonymous requests on the single web worker."""
    with _lock:
        now = monotonic()
        if len(_bursts) >= 4096:
            for key in list(_bursts):
                if not _bursts[key] or _bursts[key][-1] <= now - 60:
                    del _bursts[key]
        key = (route, client)
        if key not in _bursts and len(_bursts) >= 4096:
            raise ApplicationError(429, "busy", "Please try again in one minute.")
        hits = _bursts.setdefault(key, deque())
        while hits and hits[0] <= now - 60:
            hits.popleft()
        if len(hits) >= maximum:
            raise ApplicationError(429, "busy", "Please try again in one minute.")
        hits.append(now)


def reserve_daily(session: Session, scope: str, maximum: int) -> bool:
    """Atomically charge one outbound call. Restarts and concurrent requests share the cap."""
    if maximum < 1:
        return False
    statement = _insert(DailyUsage, session.get_bind().dialect.name).values(
        day=datetime.now(UTC).date(), scope=scope, requests=1,
    )
    result = session.scalar(statement.on_conflict_do_update(
        index_elements=["day", "scope"],
        set_={"requests": DailyUsage.requests + 1},
        where=DailyUsage.requests < maximum,
    ).returning(DailyUsage.requests))
    return result is not None


def reserve_request(provider: str, interval: float) -> None:
    with _lock:
        now = monotonic()
        wait = _next_request.get(provider, 0) - now
        if wait > 0:
            raise ApplicationError(429, "provider_busy", f"Please retry in {int(wait) + 1} seconds.")
        _next_request[provider] = now + interval

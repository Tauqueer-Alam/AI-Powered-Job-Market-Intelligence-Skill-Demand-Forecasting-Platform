"""One quota per provider per process, shared across request-scoped clients."""
from threading import Lock
from time import monotonic

from app.core.exceptions import ApplicationError

_lock = Lock()
_next_request: dict[str, float] = {}


def reserve_request(provider: str, interval: float) -> None:
    with _lock:
        now = monotonic()
        wait = _next_request.get(provider, 0) - now
        if wait > 0:
            raise ApplicationError(429, "provider_busy", f"Please retry in {int(wait) + 1} seconds.")
        _next_request[provider] = now + interval

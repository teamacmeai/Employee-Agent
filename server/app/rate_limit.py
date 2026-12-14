from collections import defaultdict, deque
import time

MAX_FAILURES = 30
WINDOW_SECONDS = 600

_failures: dict[str, deque[float]] = defaultdict(deque)


def _prune(ip: str, now: float) -> deque[float]:
    q = _failures[ip]
    cutoff = now - WINDOW_SECONDS
    while q and q[0] <= cutoff:
        q.popleft()
    if not q:
        _failures.pop(ip, None)
    return q


def is_limited(ip: str) -> int | None:
    """Return Retry-After seconds if IP is rate-limited, else None."""
    now = time.monotonic()
    q = _prune(ip, now)
    if len(q) >= MAX_FAILURES:
        retry_after = int(q[0] + WINDOW_SECONDS - now) + 1
        return max(1, retry_after)
    return None


def record_failure(ip: str) -> None:
    """Record a failed code attempt for the given IP."""
    now = time.monotonic()
    _prune(ip, now)
    _failures[ip].append(now)


def clear_limiter() -> None:
    """Clear all recorded failures (for tests)."""
    _failures.clear()

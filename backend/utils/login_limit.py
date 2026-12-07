"""Slows down password guessing on /auth/login.

After MAX_FAILS wrong passwords for one email within WINDOW, that email gets 429 "Too many wrong
passwords" until the window has passed. A correct password clears the count. Counted per email
(not per IP: behind Render's proxy every student would share one IP).

Kept in memory: fine for the single backend process QuiZee runs; with several processes each one
counts on its own (still a limit, just a looser one), and a restart clears the counts.
"""
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional

MAX_FAILS = 10
WINDOW = 10 * 60  # seconds

_fails: Dict[str, Deque[float]] = defaultdict(deque)


def _trim(q: Deque[float], now: float) -> None:
    while q and now - q[0] > WINDOW:
        q.popleft()


def blocked_for(email: str, now: Optional[float] = None) -> int:
    """Seconds this email must wait before trying again (0 = may try now)."""
    now = time.time() if now is None else now
    q = _fails.get(email)
    if not q:
        return 0
    _trim(q, now)
    if not q:
        _fails.pop(email, None)
        return 0
    if len(q) < MAX_FAILS:
        return 0
    return max(1, int(WINDOW - (now - q[0])) + 1)


def record_failure(email: str, now: Optional[float] = None) -> None:
    now = time.time() if now is None else now
    q = _fails[email]
    _trim(q, now)
    q.append(now)
    if len(_fails) > 50_000:  # keep memory bounded if someone sprays random emails
        for k in list(_fails)[:10_000]:
            _fails.pop(k, None)


def clear(email: str) -> None:
    _fails.pop(email, None)

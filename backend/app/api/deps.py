"""Session authentication, role checks and a small in-process rate limiter."""
from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models import User
from app.services.auth import user_for_token

ROLE_RANK = {"trainee": 0, "processor": 1, "underwriter": 2, "supervisor": 3, "admin": 4}
SESSION_COOKIE = "copilot_session"


def session_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return request.cookies.get(SESSION_COOKIE)


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = user_for_token(db, session_token(request))
    if not user:
        raise HTTPException(401, "Please sign in.")
    return user


def require_role(minimum: str):  # noqa: ANN201
    def dep(user: User = Depends(current_user)) -> User:
        ensure_role(user, minimum)
        return user
    return dep


def ensure_role(user: User, minimum: str) -> None:
    if ROLE_RANK.get(user.role, 0) < ROLE_RANK[minimum]:
        raise HTTPException(403, f"This action requires the '{minimum}' role or higher (you are '{user.role}').")


_hits: dict[str, deque] = defaultdict(deque)


def _limit(key: str, limit: int, message: str) -> None:
    now = time.monotonic()
    q = _hits[key]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(429, message)
    q.append(now)


def _client(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def ai_rate_limit(request: Request) -> None:
    _limit(f"ai:{_client(request)}", get_settings().api_rate_limit_per_minute,
           "Too many AI requests. Please wait a minute.")


def login_rate_limit(request: Request) -> None:
    _limit(f"login:{_client(request)}", get_settings().api_rate_limit_per_minute,
           "Too many sign-in attempts. Please wait a minute.")

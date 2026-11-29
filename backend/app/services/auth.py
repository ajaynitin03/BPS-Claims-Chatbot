"""Local session authentication (scrypt password hashes, opaque tokens, lockout).

Suitable for a local prototype. Enterprise deployment should replace this with SSO (OIDC / Entra ID); the
rest of the application only depends on `current_user`.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AuthSession, User, utcnow
from app.services.audit import audit

MAX_ATTEMPTS = 5
LOCK_MINUTES = 5


class AuthError(ValueError):
    pass


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$")
    except ValueError:
        return False
    actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1, dklen=32)
    return hmac.compare_digest(actual.hex(), digest)


def _aware(dt):  # noqa: ANN001, ANN202  -- SQLite drops tzinfo; everything is stored in UTC
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_session(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    db.execute(delete(AuthSession).where(AuthSession.expires_at < utcnow()))
    db.add(AuthSession(token_hash=_hash_token(token), user_id=user.id,
                       expires_at=utcnow() + timedelta(hours=get_settings().session_hours)))
    audit(db, actor=user.username, role=user.role, action="SIGNED_IN", entity_type="user", entity_ref=user.username)
    db.commit()
    return token


def login(db: Session, username: str, password: str) -> tuple[str, User]:
    user = db.scalar(select(User).where(User.username == username))
    generic = AuthError("Incorrect username or password.")
    if not user:
        hash_password(password)  # keep timing similar for unknown users
        raise generic
    if user.locked_until and _aware(user.locked_until) > utcnow():
        raise AuthError("Too many failed attempts. Try again in a few minutes.")
    if not verify_password(password, user.password_hash):
        user.failed_attempts += 1
        if user.failed_attempts >= MAX_ATTEMPTS:
            user.locked_until = utcnow() + timedelta(minutes=LOCK_MINUTES)
            user.failed_attempts = 0
            audit(db, actor=username, role=user.role, action="ACCOUNT_LOCKED", entity_type="user", entity_ref=username)
        db.commit()
        raise generic
    user.failed_attempts, user.locked_until = 0, None
    return issue_session(db, user), user


def user_for_token(db: Session, token: str | None) -> User | None:
    if not token:
        return None
    row = db.scalar(select(AuthSession).where(AuthSession.token_hash == _hash_token(token)))
    if not row or _aware(row.expires_at) < utcnow():
        return None
    return row.user


def logout(db: Session, token: str | None) -> None:
    if token:
        db.execute(delete(AuthSession).where(AuthSession.token_hash == _hash_token(token)))
        db.commit()

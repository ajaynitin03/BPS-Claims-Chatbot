"""Sign-in endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import SESSION_COOKIE, current_user, login_rate_limit, session_token
from app.core.config import get_settings
from app.db.session import get_db
from app.models import User
from app.services import auth

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class QuickLoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=64)


def user_info(u: User) -> dict:
    return {"username": u.username, "display_name": u.display_name, "role": u.role,
            "authority_level": u.authority_level}


def set_cookie(response: Response, token: str) -> None:
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="strict", path="/api",
                        max_age=get_settings().session_hours * 3600)


@router.get("/options")
def options(db: Session = Depends(get_db)):
    s = get_settings()
    accounts = [user_info(u) for u in db.scalars(select(User).order_by(User.id))] if s.demo_quick_login else []
    return {"quick_login": s.demo_quick_login, "accounts": accounts, "org_name": s.org_name,
            "environment_label": s.environment_label}


@router.post("/login", dependencies=[Depends(login_rate_limit)])
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)):
    try:
        token, user = auth.login(db, body.username, body.password)
    except auth.AuthError as e:
        raise HTTPException(401, str(e)) from e
    set_cookie(response, token)
    return {"user": user_info(user), "token": token}


@router.post("/quick-login", dependencies=[Depends(login_rate_limit)])
def quick_login(body: QuickLoginIn, response: Response, db: Session = Depends(get_db)):
    if not get_settings().demo_quick_login:
        raise HTTPException(403, "Quick sign-in is disabled.")
    user = db.scalar(select(User).where(User.username == body.username))
    if not user:
        raise HTTPException(401, "Unknown demo account.")
    token = auth.issue_session(db, user)
    set_cookie(response, token)
    return {"user": user_info(user), "token": token}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    auth.logout(db, session_token(request))
    response.delete_cookie(SESSION_COOKIE, path="/api")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_info(user)


@router.get("/session")
def session_status(request: Request, db: Session = Depends(get_db)):
    """Who is signed in, if anyone. Returns 200 either way so a signed-out page load is not an error."""
    user = auth.user_for_token(db, session_token(request))
    return {"user": user_info(user) if user else None}

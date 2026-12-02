"""Academy: the video, the knowledge check, the final assessment, the certificate, and the supervisor's view."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import current_user, require_role
from app.db.session import get_db
from app.models import User
from app.services.academy import analytics, service
from app.services.academy.content import course

router = APIRouter(prefix="/api/academy", tags=["academy"], dependencies=[Depends(current_user)])


class Beat(BaseModel):
    model_config = ConfigDict(extra="forbid")
    position: float = Field(ge=0, le=100000)
    playing: bool = True


class StartAttempt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(pattern="^(check|final)$")


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_id: str = Field(min_length=1, max_length=16)
    option: int = Field(ge=0, le=9)


@router.get("/me")
def me(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.overview(db, user)


@router.get("/transcript")
def transcript():
    return {"cues": course().transcript}


@router.get("/video")
def video():
    c = course()
    path = c.folder / "media" / c.video["file"]
    if not path.is_file():
        raise HTTPException(404, "The course video is not installed.")
    return FileResponse(path, media_type="video/mp4", headers={"Cache-Control": "private, max-age=3600"})


def _film_file(film_id: str, key: str):
    film = next((f for f in course().data.get("films", []) if f["id"] == film_id), None)
    path = course().folder / "media" / film[key] if film else None
    if path is None or not path.is_file():
        raise HTTPException(404, "No such film is installed.")
    return path


@router.get("/films/{film_id}")
def film(film_id: str):
    return FileResponse(_film_file(film_id, "file"), media_type="video/mp4", headers={"Cache-Control": "private, max-age=3600"})


@router.get("/films/{film_id}/poster")
def film_poster(film_id: str):
    return FileResponse(_film_file(film_id, "poster"), media_type="image/jpeg")


@router.get("/poster")
def poster():
    c = course()
    path = c.folder / "media" / c.video["poster"]
    if not path.is_file():
        raise HTTPException(404, "No poster.")
    return FileResponse(path, media_type="image/jpeg")


@router.post("/video/heartbeat")
def heartbeat(body: Beat, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.heartbeat(db, user, body.position, body.playing)


@router.post("/attempts", status_code=201)
def start(body: StartAttempt, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.start_attempt(db, user, body.kind)


@router.get("/attempts/{ref}")
def attempt(ref: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.get_attempt(db, user, ref)


@router.put("/attempts/{ref}/answer")
def answer(ref: str, body: Answer, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.answer(db, user, ref, body.question_id, body.option)


@router.post("/attempts/{ref}/submit")
def submit(ref: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.submit(db, user, ref)


@router.get("/certificate/verify/{code}")
def verify(code: str, db: Session = Depends(get_db)):
    return service.verify_certificate(db, code[:24])


# ---- supervisors ------------------------------------------------------------------------------------------

@router.get("/team")
def team(db: Session = Depends(get_db), _: User = Depends(require_role("supervisor"))):
    return analytics.team(db)


@router.get("/team/learner/{username}")
def learner(username: str, db: Session = Depends(get_db), _: User = Depends(require_role("supervisor"))):
    out = analytics.learner_detail(db, username[:64])
    if out is None:
        raise HTTPException(404, "No such learner.")
    return out


@router.get("/team.csv")
def team_csv(db: Session = Depends(get_db), _: User = Depends(require_role("supervisor"))):
    return Response(analytics.learners_csv(db), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="academy-learners.csv"'})

"""Knowledge Center endpoints: search, read an article, check and import a new version, compare versions.

Open to every signed-in person to read. Importing is for supervisors and administrators.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import current_user, require_role
from app.db.session import get_db
from app.models import User
from app.services.audit import audit
from app.services.kc import importer
from app.services.kc import library as kclib

kc_router = APIRouter(prefix="/api/kc", tags=["kc"], dependencies=[Depends(current_user)])


class KCFile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filename: str = Field(default="article.kc.yaml", max_length=120)
    content: str = Field(min_length=1, max_length=importer.MAX_BYTES)


@kc_router.get("/search")
def kc_search(q: str = Query("", max_length=120)):
    return {"query": q, "results": kclib.search(q)}


@kc_router.post("/validate")
def kc_validate(body: KCFile, _: User = Depends(require_role("supervisor"))):
    """Checks an article and reports problems. Saves nothing."""
    return importer.check(body.filename, body.content)


@kc_router.post("/import")
def kc_import(body: KCFile, user: User = Depends(require_role("supervisor")), db: Session = Depends(get_db)):
    report = importer.save(db, body.filename, body.content)
    if not report["ok"]:
        raise HTTPException(422, {"message": "The article was not saved.", **report})
    audit(db, actor=user.username, role=user.role, action="KC_IMPORTED", entity_type="kc",
          entity_ref=report["info"]["kc_id"], new={"version": report["info"]["version"], "file": report["saved_as"]})
    db.commit()
    return report


@kc_router.post("/convert")
async def kc_convert(file: UploadFile = File(...), _: User = Depends(require_role("supervisor"))):
    """A Word file becomes a Markdown draft to finish and import. Nothing is saved."""
    data = await file.read(5_000_001)
    if len(data) > 5_000_000 or not data.startswith(b"PK") or not (file.filename or "").lower().endswith(".docx"):
        raise HTTPException(422, "Upload a Word file (.docx) under 5 MB.")
    try:
        return {"markdown": importer.docx_to_markdown(data)}
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, "That Word file could not be read.") from e


@kc_router.get("/{kc_id}/versions")
def kc_versions(kc_id: str):
    return {"kc_id": kc_id, "versions": importer.versions(kc_id)}


@kc_router.get("/{kc_id}/diff")
def kc_diff(kc_id: str, a: str = Query(max_length=16), b: str = Query(max_length=16)):
    result = importer.diff(kc_id, a, b)
    if result is None:
        raise HTTPException(404, "One of those versions is not available.")
    return result


@kc_router.get("/{kc_id}")
def kc_page(kc_id: str):
    kc = kclib.get(kc_id)
    if kc is None:
        raise HTTPException(404, "KC article not found")
    return kc.public()



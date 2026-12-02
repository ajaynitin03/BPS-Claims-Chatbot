"""Assistant chat: conversations, streamed replies, attachments, stop and feedback. Private to each person."""
from __future__ import annotations

import contextvars
import io
import json
import queue
import threading
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api import serializers as ser
from app.api.deps import ai_rate_limit, current_user, require_role
from app.core.config import get_settings
from app.db.session import get_db
from app.models import ChatAttachment, ChatMessage, Conversation, User, utcnow
from app.schemas.api import ChatCreate, ChatFeedback, ChatSend, ChatUpdate
from app.services.ai import safety
from app.services.ai.service import get_ai_service
from app.services.chat import engine, gaps
from app.services.documents.ocr import ocr_image
from app.services.documents.scan import MalwareDetected, ScanUnavailable, scan_bytes
from app.services.documents.upload import read_upload, safe_filename, validate_upload
from app.services.simulator import service as sim_service



class GapHandled(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(min_length=1, max_length=200)
    handled: bool = True


router = APIRouter(prefix="/api/chat", dependencies=[Depends(current_user)])

IMAGE_TYPES = {".png": (b"\x89PNG\r\n\x1a\n", "image/png"), ".jpg": (b"\xff\xd8\xff", "image/jpeg"),
               ".jpeg": (b"\xff\xd8\xff", "image/jpeg")}
MAX_IMAGE_SIDE = 1600
MAX_FILES_PER_CHAT = 20


def _owned(db: Session, conversation_id: int, user: User) -> Conversation:
    c = db.get(Conversation, conversation_id)
    if c is None or c.owner != user.username:
        raise HTTPException(404, "Chat not found")
    return c


def _owned_message(db: Session, message_id: int, user: User) -> ChatMessage:
    m = db.get(ChatMessage, message_id)
    if m is None or m.conversation.owner != user.username:
        raise HTTPException(404, "Message not found")
    return m


def _conversation(c: Conversation) -> dict:
    return {"id": c.id, "title": c.title, "pinned": c.pinned,
            "created_at": ser.iso(c.created_at), "updated_at": ser.iso(c.updated_at)}


def _message(m: ChatMessage) -> dict:
    status = m.status
    if status == "streaming" and m.id not in engine.ACTIVE:
        status = "stopped"  # the server restarted while this was being written
    return {"id": m.id, "role": m.role, "content": m.content, "status": status, "sources": m.sources,
            "attachments": m.attachments, "suggestions": m.suggestions, "provider": m.provider,
            "model": m.model, "notice": m.notice, "feedback": m.feedback, "created_at": ser.iso(m.created_at)}


def _attachment(a: ChatAttachment) -> dict:
    return {"id": a.id, "name": a.filename, "kind": a.kind, "size": a.size_bytes}


def _remove_files(attachments: list[ChatAttachment]) -> None:
    for a in attachments:
        if a.storage_path:
            (get_settings().storage_dir / a.storage_path).unlink(missing_ok=True)


# ---- conversations -----------------------------------------------------------------------------------

@router.get("/conversations")
def conversations(q: str = Query("", max_length=80), db: Session = Depends(get_db),
                  user: User = Depends(current_user)):
    query = select(Conversation).where(Conversation.owner == user.username)
    if q.strip():
        like = f"%{q.strip().replace('%', '').replace('_', ' ')}%"
        hits = select(ChatMessage.conversation_id).where(ChatMessage.content.ilike(like))
        query = query.where(or_(Conversation.title.ilike(like), Conversation.id.in_(hits)))
    rows = db.scalars(query.order_by(Conversation.pinned.desc(), Conversation.updated_at.desc()).limit(100)).all()
    return {"items": [_conversation(c) for c in rows]}


@router.post("/conversations", status_code=201)
def create(body: ChatCreate | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = Conversation(owner=user.username, title="New chat")
    db.add(c)
    db.commit()
    return _conversation(c)


@router.get("/conversations/{conversation_id}")
def detail(conversation_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = _owned(db, conversation_id, user)
    return {**_conversation(c), "messages": [_message(m) for m in c.messages]}


@router.patch("/conversations/{conversation_id}")
def update(conversation_id: int, body: ChatUpdate, db: Session = Depends(get_db),
           user: User = Depends(current_user)):
    c = _owned(db, conversation_id, user)
    if body.title is not None:
        c.title = body.title
    if body.pinned is not None:
        c.pinned = body.pinned
    db.commit()
    return _conversation(c)


@router.delete("/conversations/{conversation_id}")
def remove(conversation_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = _owned(db, conversation_id, user)
    for m in c.messages:
        if m.id in engine.ACTIVE:
            engine.ACTIVE[m.id].set()
    _remove_files(c.attachments)
    db.delete(c)
    db.commit()
    return {"deleted": conversation_id}


LOCKED_MESSAGE = "The assistant is switched off while a Test is in progress. Finish the test to use it again."


def assistant_open(db: Session = Depends(get_db), user: User = Depends(current_user)) -> None:
    """Server-side lock: nobody can ask the assistant mid-test, whatever the browser does."""
    if sim_service.active_test(db, user.username) is not None:
        raise HTTPException(403, LOCKED_MESSAGE)


@router.get("/status")
def status(db: Session = Depends(get_db), user: User = Depends(current_user)):
    t = sim_service.active_test(db, user.username)
    return {"locked": t is not None, "message": LOCKED_MESSAGE if t else "",
            "test": {"ref": t.ref, "scenario_id": t.scenario_id, "kc_id": t.kc_id} if t else None}


@router.get("/gaps")
def question_gaps(handled: bool = False, db: Session = Depends(get_db), _: User = Depends(require_role("supervisor"))):
    """Questions the assistant could not answer from the KCs, most asked first. Tells a supervisor which KC is missing."""
    return {"gaps": gaps.summarize(db, include_handled=handled)}


@router.post("/gaps/handled")
def mark_gap(body: GapHandled, db: Session = Depends(get_db), _: User = Depends(require_role("supervisor"))):
    changed = gaps.set_handled(db, body.key, body.handled)
    if not changed:
        raise HTTPException(404, "Question not found")
    db.commit()
    return {"updated": changed}


@router.get("/starters")
def starters():
    prompts = [
        {"group": "How do I…", "text": "How do I open a member account?"},
        {"group": "How do I…", "text": "How do I process a VPP non automatic renewal?"},
        {"group": "What if…", "text": "What do I do if the Member Number does not match?"},
        {"group": "What if…", "text": "What if the policy address does not match the physical address?"},
        {"group": "Errors", "text": "What happens if the renewal shows a system error?"},
        {"group": "Where…", "text": "Which channel do I choose in Conversant, and why?"},
    ]
    return {"prompts": prompts, "mode": get_ai_service().status()["mode"],
            "model": get_ai_service().status()["model"]}


# ---- messages ----------------------------------------------------------------------------------------

def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def _reply_to(db: Session, c: Conversation, user_message: ChatMessage) -> StreamingResponse:
    reply = ChatMessage(conversation_id=c.id, role="assistant", status="streaming")
    db.add(reply)
    c.updated_at = utcnow()
    db.commit()
    start = {"conversation": _conversation(c), "user_message": _message(user_message), "reply_id": reply.id}
    events: queue.Queue = queue.Queue()
    cancel = threading.Event()
    engine.ACTIVE[reply.id] = cancel
    reply_id = reply.id
    threading.Thread(
        target=contextvars.copy_context().run, daemon=True,
        args=(engine.run_turn, reply_id, lambda e, d: events.put((e, d)), lambda: events.put(None), cancel)).start()

    def stream():  # noqa: ANN202
        yield _sse("start", start)
        while True:
            try:
                item = events.get(timeout=10)
            except queue.Empty:
                yield ": keep-alive\n\n"
                continue
            if item is None:
                break
            yield _sse(*item)
        with Session(bind=db.get_bind()) as fresh:
            saved = fresh.get(ChatMessage, reply_id)
            if saved:
                yield _sse("done", {"message": _message(saved), "conversation": _conversation(saved.conversation)})

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


def _ensure_idle(c: Conversation) -> None:
    if any(m.id in engine.ACTIVE for m in c.messages):
        raise HTTPException(409, "A reply is still being written. Stop it first.")


def _delete_from(db: Session, c: Conversation, first_id: int) -> None:
    for m in [m for m in c.messages if m.id >= first_id]:
        c.messages.remove(m)
        db.delete(m)
    db.flush()


@router.post("/conversations/{conversation_id}/messages", dependencies=[Depends(assistant_open), Depends(ai_rate_limit)])
def send(conversation_id: int, body: ChatSend, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = _owned(db, conversation_id, user)
    _ensure_idle(c)
    if not body.content and not body.attachment_ids:
        raise HTTPException(422, "Type a message or attach a file.")
    files = {a.id: a for a in c.attachments}
    if any(i not in files for i in body.attachment_ids):
        raise HTTPException(404, "Attachment not found in this chat")
    if body.edit_message_id is not None:
        target = next((m for m in c.messages if m.id == body.edit_message_id and m.role == "user"), None)
        if target is None:
            raise HTTPException(404, "Message not found")
        _delete_from(db, c, target.id)
    message = ChatMessage(conversation_id=c.id, role="user", content=body.content,
                          attachments=[_attachment(files[i]) for i in body.attachment_ids])
    db.add(message)
    if c.title == "New chat":
        title = " ".join(body.content.split()) or files[body.attachment_ids[0]].filename
        c.title = title if len(title) <= 60 else title[:57].rstrip() + "…"
    db.commit()
    db.refresh(c)
    return _reply_to(db, c, message)


@router.post("/conversations/{conversation_id}/regenerate", dependencies=[Depends(assistant_open), Depends(ai_rate_limit)])
def regenerate(conversation_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = _owned(db, conversation_id, user)
    _ensure_idle(c)
    last = next((m for m in reversed(c.messages) if m.role == "user"), None)
    if last is None:
        raise HTTPException(409, "There is nothing to answer yet.")
    for m in [m for m in c.messages if m.id > last.id]:
        c.messages.remove(m)
        db.delete(m)
    db.commit()
    return _reply_to(db, c, last)


@router.post("/messages/{message_id}/stop")
def stop(message_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _owned_message(db, message_id, user)
    signal = engine.ACTIVE.get(message_id)
    if signal:
        signal.set()
    return {"stopping": bool(signal)}


@router.patch("/messages/{message_id}")
def feedback(message_id: int, body: ChatFeedback, db: Session = Depends(get_db),
             user: User = Depends(current_user)):
    m = _owned_message(db, message_id, user)
    if m.role != "assistant":
        raise HTTPException(409, "Only replies can be rated.")
    if "feedback" in body.model_fields_set:
        m.feedback = body.feedback
    db.commit()
    return _message(m)


# ---- attachments -------------------------------------------------------------------------------------

def _prepare_image(filename: str, data: bytes, suffix: str) -> tuple[bytes, str, str]:
    """Checks, scans, shrinks and strips metadata from a picture. Returns (bytes, mime type, readable text)."""
    magic, mime = IMAGE_TYPES[suffix]
    if not data.startswith(magic):
        raise HTTPException(400, f"File content does not match the {suffix} extension.")
    try:
        scan_bytes(data, suffix)
    except (MalwareDetected, ScanUnavailable) as e:
        raise HTTPException(400, str(e)) from e
    from PIL import Image
    try:
        image = Image.open(io.BytesIO(data))
        if image.width * image.height > 30_000_000:
            raise HTTPException(400, "Image dimensions are too large.")
        image.load()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, "Image could not be read.") from e
    image = image.convert("RGB")
    image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    out = io.BytesIO()
    image.save(out, "PNG" if mime == "image/png" else "JPEG")  # re-encoding drops EXIF and other metadata
    try:
        text = ocr_image(image)
    except Exception:  # OCR is a bonus for pictures; without it the file is still usable
        text = ""
    blocked = safety.blocked_pii(text)
    if blocked:
        raise HTTPException(400, f"The picture appears to contain real sensitive data ({', '.join(blocked)}); refused.")
    return out.getvalue(), mime, text


def _store_attachment(db: Session, c: Conversation, filename: str, data: bytes, attested: bool) -> ChatAttachment:
    if not attested:
        raise HTTPException(400, "Confirm the file is synthetic. Real documents are not permitted.")
    suffix = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    name = safe_filename(filename)
    if suffix in IMAGE_TYPES:
        if len(data) == 0:
            raise HTTPException(400, "File is empty.")
        stored, mime, text = _prepare_image(filename, data, suffix)
        path = f"CHAT-{uuid.uuid4().hex[:16]}{suffix}"
        (get_settings().storage_dir / path).write_bytes(stored)
        a = ChatAttachment(conversation_id=c.id, filename=name, content_type=mime, kind="image",
                           size_bytes=len(stored), text_content=text[:50_000], storage_path=path)
    else:
        parsed, _ = validate_upload(filename, data, attested)
        a = ChatAttachment(conversation_id=c.id, filename=name, content_type=parsed.content_type, kind="text",
                           size_bytes=len(data), text_content=parsed.text[:50_000], storage_path="")
    db.add(a)
    db.commit()
    return a


@router.post("/conversations/{conversation_id}/attachments", status_code=201, dependencies=[Depends(assistant_open)])
async def attach(conversation_id: int, file: UploadFile = File(...), synthetic_attestation: bool = Form(False),
                 db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = _owned(db, conversation_id, user)
    if len(c.attachments) >= MAX_FILES_PER_CHAT:
        raise HTTPException(409, f"A chat can hold up to {MAX_FILES_PER_CHAT} files.")
    data = await read_upload(file)
    a = await run_in_threadpool(_store_attachment, db, c, file.filename or "file", data, synthetic_attestation)
    return _attachment(a)


@router.get("/attachments/{attachment_id}/image")
def image(attachment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    a = db.get(ChatAttachment, attachment_id)
    if a is None or a.kind != "image" or db.get(Conversation, a.conversation_id).owner != user.username:
        raise HTTPException(404, "Image not found")
    path = get_settings().storage_dir / a.storage_path
    if not path.is_file():
        raise HTTPException(404, "Image not found")
    return FileResponse(path, media_type=a.content_type)

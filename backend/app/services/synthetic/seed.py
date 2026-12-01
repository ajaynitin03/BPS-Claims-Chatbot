"""Synthetic Demo Data Reset: rebuild the database and knowledge index to a known starting state."""
from __future__ import annotations

from sqlalchemy import inspect

from app.core.config import get_settings
from app.db.session import SessionLocal, create_all, drop_all, get_engine
from app.models import User
from app.services.audit import archive, audit
from app.services.auth import hash_password
from app.services.knowledge.ingest import ingest

# username, display name, role
USERS = [("trainee.demo", "Tara Trainee", "trainee"), ("processor.demo", "Priya Processor", "processor"),
         ("underwriter.demo", "Uma Underwriter", "underwriter"), ("senior.demo", "Sam Senior Underwriter", "underwriter"),
         ("supervisor.demo", "Sasha Supervisor", "supervisor"), ("admin.demo", "Alex Admin", "admin")]


def reset_demo_data(actor: str = "system", role: str = "admin") -> dict:
    settings = get_settings()
    if inspect(get_engine()).has_table("audit_logs"):
        columns = {c["name"] for c in inspect(get_engine()).get_columns("audit_logs")}
        if "entry_hash" in columns:
            with SessionLocal() as old:
                archive(old, settings.audit_archive_dir)  # history survives the reset
    drop_all()
    create_all()
    for pattern in ("DOC-*", "CHAT-*"):  # only files this application created
        for f in settings.storage_dir.glob(pattern):
            f.unlink(missing_ok=True)
    with SessionLocal() as db:
        password = hash_password(settings.demo_password)
        for username, display, user_role in USERS:
            db.add(User(username=username, display_name=display, role=user_role, password_hash=password))
        db.commit()
        kb = ingest(db, settings.knowledge_dir, settings.index_path)
        summary = {"users": len(USERS), "knowledge_documents": kb["documents"], "knowledge_chunks": kb["chunks"],
                   "knowledge_errors": kb["errors"]}
        audit(db, actor=actor, role=role, action="DEMO_DATA_RESET", entity_type="system", entity_ref="demo",
              new=summary)
        db.commit()
        return summary

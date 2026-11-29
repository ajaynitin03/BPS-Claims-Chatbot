"""Persist a validated document: file stored outside any web root, fields recorded as reviewable extractions."""
from __future__ import annotations

import re
import uuid

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Application, Claim, Document, DocumentExtraction
from app.services.documents.parser import ParsedDocument


def safe_filename(name: str) -> str:
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    return re.sub(r"[^A-Za-z0-9._-]", "_", base)[:128] or "document"


def store_document(db: Session, *, parsed: ParsedDocument, data: bytes, filename: str, doc_type: str,
                   application: Application | None = None, claim: Claim | None = None,
                   uploaded_by: str = "system", scan_status: str = "not_scanned") -> Document:
    ref = f"DOC-{uuid.uuid4().hex[:12].upper()}"
    ext = "." + filename.rsplit(".", 1)[-1].lower()
    path = get_settings().storage_dir / f"{ref}{ext}"  # server-generated name: no path traversal
    path.write_bytes(data)
    doc = Document(
        document_ref=ref, application_id=application.id if application else None,
        claim_id=claim.id if claim else None, doc_type=doc_type, filename=safe_filename(filename),
        content_type=parsed.content_type, sha256=parsed.sha256, size_bytes=len(data), storage_path=path.name,
        text_content=parsed.text[:100_000], readability_score=parsed.readability, uploaded_by=uploaded_by,
        extraction_method=parsed.method, scan_status=scan_status)
    db.add(doc)
    db.flush()
    for name, value in parsed.fields.items():
        db.add(DocumentExtraction(
            document_id=doc.id, field_name=name, value=value, confidence=parsed.confidence, method=parsed.method))
    return doc


def effective_fields(doc: Document) -> tuple[dict, float | None]:
    """Latest non-rejected value per field. Human corrections win over parser and AI output."""
    rank = {"ocr": 1, "deterministic_parser": 1, "ai_extraction": 0, "human_correction": 3}
    best: dict[str, tuple[int, int, str | None, float]] = {}
    for e in doc.extractions:
        if e.review_status == "rejected":
            continue
        key = (rank.get(e.method, 0), e.id)
        if e.field_name not in best or key > best[e.field_name][:2]:
            best[e.field_name] = (*key, e.value, e.confidence)
    fields = {k: v[2] for k, v in best.items() if v[2] is not None}
    confs = [v[3] for v in best.values()]
    return fields, (min(confs) if confs else None)

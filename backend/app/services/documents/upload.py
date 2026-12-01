"""Chat attachments: size limit, file name, then scan, parse and screen the content."""
from __future__ import annotations

import re

from fastapi import HTTPException, UploadFile

from app.core.config import get_settings
from app.services.ai import safety
from app.services.documents.parser import DocumentRejected, parse_document
from app.services.documents.scan import MalwareDetected, ScanUnavailable, scan_bytes


def safe_filename(name: str) -> str:
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    return re.sub(r"[^A-Za-z0-9._-]", "_", base)[:128] or "document"


async def read_upload(file: UploadFile) -> bytes:
    limit = get_settings().max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File exceeds the {limit // (1024 * 1024)} MB limit.")
    return data


def validate_upload(filename: str, data: bytes, synthetic_attestation: bool):  # noqa: ANN201
    """Scan, parse and screen an upload. Runs in a worker thread (OCR needs one)."""
    if not synthetic_attestation:
        raise HTTPException(400, "Confirm the document is synthetic. Real documents are not permitted.")
    suffix = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    try:
        parsed = parse_document(filename, data, get_settings().max_upload_bytes)
        scan_status = scan_bytes(data, suffix)
    except (DocumentRejected, MalwareDetected, ScanUnavailable) as e:
        raise HTTPException(400, str(e)) from e
    blocked = safety.blocked_pii(parsed.text)
    if blocked:
        raise HTTPException(400, f"Document appears to contain real sensitive data ({', '.join(blocked)}); refused.")
    return parsed, scan_status

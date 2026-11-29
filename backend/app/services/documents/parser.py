"""Safe document intake: type/size allow-list, text extraction (incl. DOCX and OCR), labelled-field parsing.

Deterministic parsing runs first (free, reproducible). AI extraction is an optional second opinion.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from dataclasses import dataclass

from app.services.documents.ocr import OCRUnavailable, ocr_image

ALLOWED_EXTENSIONS = {
    ".txt": "text/plain", ".md": "text/markdown", ".pdf": "application/pdf", ".json": "application/json",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
}
GARBLE_CHARS = set("░▒▓█�¤§¶")
DETERMINISTIC_CONFIDENCE = 0.95
OCR_CONFIDENCE = 0.75  # Windows OCR gives no per-word score; OCR output is always flagged for review
MAX_PDF_PAGES = 50
MAX_OCR_PAGES = 5
MAX_IMAGE_PIXELS = 30_000_000
MAX_DOCX_UNCOMPRESSED = 40 * 1024 * 1024
_FIELD_LINE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9 '/()#&-]{1,48}?)\s*:\s*(.+?)\s*$")
_SKIP_LABELS = {"note", "notice", "disclaimer", "synthetic", "warning"}

DOC_TYPE_ALIASES = {
    "driver license": "drivers_license", "drivers license": "drivers_license", "driver's license": "drivers_license",
    "vehicle registration": "vehicle_registration", "identity document": "identity_document",
    "government id": "identity_document", "property deed": "property_deed_or_purchase_agreement",
    "purchase agreement": "property_deed_or_purchase_agreement",
    "property inspection report": "property_inspection_report", "inspection report": "inspection_report",
    "lease agreement": "lease_agreement", "rental lease sample": "rental_lease_sample",
    "signed application form": "signed_application_form",
    "attending physician statement": "attending_physician_statement",
    "first notice of loss": "fnol_report", "fnol": "fnol_report", "police report": "police_report",
    "repair estimate": "repair_estimate", "contractor estimate": "contractor_estimate",
    "photo description": "photos_description", "photos description": "photos_description",
    "property inventory": "property_inventory", "claimant statement": "claimant_statement",
    "death certificate": "death_certificate", "beneficiary identity document": "beneficiary_identity_document",
}


class DocumentRejected(ValueError):
    pass


@dataclass
class ParsedDocument:
    text: str
    content_type: str
    sha256: str
    fields: dict[str, str]
    detected_doc_type: str | None
    readability: float
    method: str = "deterministic_parser"  # or "ocr"

    @property
    def confidence(self) -> float:
        base = OCR_CONFIDENCE if self.method == "ocr" else DETERMINISTIC_CONFIDENCE
        return round(base * self.readability, 3)


def snake(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")


def readability_score(text: str) -> float:
    chars = [c for c in text if not c.isspace()]
    if not chars:
        return 0.0
    bad = sum(1 for c in chars if c in GARBLE_CHARS or (ord(c) < 32))
    return round(1 - bad / len(chars), 3)


def parse_fields(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in text.splitlines():
        if line.lstrip().startswith((">", "#", "*")):
            continue
        m = _FIELD_LINE.match(line)
        if not m:
            continue
        key = snake(m.group(1))
        if key in _SKIP_LABELS or key in fields:
            continue
        fields[key] = m.group(2)
    return fields


def repair_ocr_fields(fields: dict[str, str]) -> dict[str, str]:
    """Only safe, rule-based repairs: a real VIN never contains I, O or Q and never contains spaces."""
    if "vin" in fields:
        fields["vin"] = fields["vin"].replace(" ", "").upper().translate(str.maketrans("IOQ", "100"))
    return fields


def detect_doc_type(fields: dict[str, str]) -> str | None:
    raw = fields.get("document_type")
    if not raw:
        return None
    label = re.sub(r"\(.*?\)", "", raw).strip().lower()
    return DOC_TYPE_ALIASES.get(label) or snake(label) or None


def _read_pdf(data: bytes) -> tuple[str, str]:
    if not data.startswith(b"%PDF"):
        raise DocumentRejected("File content is not a valid PDF.")
    from pypdf import PdfReader
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise DocumentRejected("Encrypted PDFs are not accepted.")
        text = "\n".join((p.extract_text() or "") for p in reader.pages[:MAX_PDF_PAGES])
    except DocumentRejected:
        raise
    except Exception as e:
        raise DocumentRejected(f"PDF could not be read: {type(e).__name__}") from e
    if text.strip():
        return text, "deterministic_parser"
    import pypdfium2 as pdfium  # scanned PDF: render pages and OCR them
    pdf = pdfium.PdfDocument(data)
    try:
        pages = [ocr_image(pdf[i].render(scale=2).to_pil()) for i in range(min(len(pdf), MAX_OCR_PAGES))]
    finally:
        pdf.close()
    return "\n".join(pages), "ocr"


def _read_image(data: bytes, ext: str) -> str:
    magic = b"\x89PNG\r\n\x1a\n" if ext == ".png" else b"\xff\xd8\xff"
    if not data.startswith(magic):
        raise DocumentRejected(f"File content does not match the {ext} extension.")
    from PIL import Image
    try:
        img = Image.open(io.BytesIO(data))
        if img.width * img.height > MAX_IMAGE_PIXELS:
            raise DocumentRejected("Image dimensions are too large.")
        img.load()
    except DocumentRejected:
        raise
    except Exception as e:
        raise DocumentRejected("Image could not be read.") from e
    return ocr_image(img)


def _read_docx(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_DOCX_UNCOMPRESSED:
                raise DocumentRejected("Document expands to an unsafe size.")
            if "word/document.xml" not in z.namelist():
                raise DocumentRejected("File is not a Word document.")
        from docx import Document as Docx
        doc = Docx(io.BytesIO(data))
        lines = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells]
                lines.append(f"{cells[0].rstrip(':')}: {cells[1]}" if len(cells) == 2 else " | ".join(cells))
        return "\n".join(lines)
    except DocumentRejected:
        raise
    except Exception as e:
        raise DocumentRejected("Word document could not be read.") from e


def extract_text(filename: str, data: bytes, max_bytes: int) -> tuple[str, str, str]:
    """Returns (text, content_type, method)."""
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise DocumentRejected(f"Unsupported file type '{ext or 'none'}'. Allowed: {', '.join(ALLOWED_EXTENSIONS)}")
    if len(data) == 0:
        raise DocumentRejected("File is empty.")
    if len(data) > max_bytes:
        raise DocumentRejected(f"File exceeds the {max_bytes // (1024 * 1024)} MB limit.")
    ctype = ALLOWED_EXTENSIONS[ext]
    try:
        if ext == ".pdf":
            text, method = _read_pdf(data)
            return text, ctype, method
        if ext in (".png", ".jpg", ".jpeg"):
            return _read_image(data, ext), ctype, "ocr"
    except OCRUnavailable as e:
        raise DocumentRejected(f"This file needs OCR, which is unavailable: {e}") from e
    if ext == ".docx":
        return _read_docx(data), ctype, "deterministic_parser"
    if b"\x00" in data[:4096]:
        raise DocumentRejected("Binary content is not accepted for text documents.")
    text = data.decode("utf-8", errors="replace")
    if ext == ".json":
        try:
            obj = json.loads(text)
        except json.JSONDecodeError as e:
            raise DocumentRejected(f"Invalid JSON: {e.msg}") from e
        if isinstance(obj, dict):
            text = "\n".join(f"{k}: {v}" for k, v in obj.items() if not isinstance(v, (dict, list)))
    return text, ctype, "deterministic_parser"


def parse_document(filename: str, data: bytes, max_bytes: int) -> ParsedDocument:
    text, ctype, method = extract_text(filename, data, max_bytes)
    fields = parse_fields(text)
    if method == "ocr":
        fields = repair_ocr_fields(fields)
    return ParsedDocument(text=text, content_type=ctype, sha256=hashlib.sha256(data).hexdigest(), fields=fields,
                          detected_doc_type=detect_doc_type(fields), readability=readability_score(text),
                          method=method)

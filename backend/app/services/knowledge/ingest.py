"""Knowledge ingestion: Markdown -> frontmatter metadata -> heading-aware chunks -> DB + FTS5 index."""
from __future__ import annotations

import hashlib
import re
import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import KnowledgeChunk, KnowledgeDocument
from app.services.ai.safety import contains_injection
from app.services.kc import library as kclib
from app.services.knowledge import vectors

MAX_CHUNK_CHARS = 1800
REQUIRED_META = {"doc_id", "title", "product_line", "doc_type", "source_type", "version", "effective_date", "status",
                 "synthetic"}


@dataclass
class Chunk:
    heading_path: str
    text: str


def split_frontmatter(raw: str) -> tuple[dict, str]:
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw, re.S)
    if not m:
        raise ValueError("missing YAML frontmatter")
    meta = yaml.safe_load(m.group(1)) or {}
    missing = REQUIRED_META - set(meta)
    if missing:
        raise ValueError(f"frontmatter missing {sorted(missing)}")
    return meta, m.group(2)


def chunk_markdown(body: str) -> list[Chunk]:
    """Split on ## / ### headings; long sections are split on paragraph boundaries."""
    chunks: list[Chunk] = []
    h2 = h3 = ""
    buf: list[str] = []

    def flush() -> None:
        text = "\n".join(ln for ln in buf if not ln.startswith("> **SYNTHETIC")).strip()
        buf.clear()
        if not text or text.startswith("# ") and "\n" not in text:
            return
        path = " > ".join(x for x in (h2, h3) if x) or "Introduction"
        part = ""
        for para in re.split(r"\n\s*\n", text):
            if part and len(part) + len(para) > MAX_CHUNK_CHARS:
                chunks.append(Chunk(path, part.strip()))
                part = ""
            part += para + "\n\n"
        if part.strip():
            chunks.append(Chunk(path, part.strip()))

    for line in body.splitlines():
        if line.startswith("## "):
            flush()
            h2, h3 = line[3:].strip(), ""
        elif line.startswith("### "):
            flush()
            h3 = line[4:].strip()
        elif line.startswith("# "):
            continue
        else:
            buf.append(line)
    flush()
    return chunks


def _files(knowledge_dir: Path) -> list[Path]:
    return [*knowledge_dir.rglob("*.md"), *knowledge_dir.rglob("*.kc.yaml")]


def _kc_document(path: Path, raw: str) -> tuple[KnowledgeDocument, list[Chunk]]:
    """A KC article becomes one document: an overview, then one passage per step and per screen instruction.

    Placeholder articles are stored but never served to the assistant (the retriever only serves approved ones).
    """
    kc = kclib.parse_kc(raw, path.name)
    status = "placeholder" if kc.placeholder else kc.status
    doc = KnowledgeDocument(
        doc_id=kc.kc_id, version=kc.version, title=f"{kc.kc_id} {kc.title}", product_line=kc.product_line,
        doc_type="kc", source_type="kc", status=status, effective_date=kc.effective_date, supersedes=None,
        is_synthetic=kc.synthetic, path="", sha256=hashlib.sha256(raw.encode()).hexdigest())
    return doc, [Chunk(heading, text) for heading, text in kclib.chunks(kc)]


def sync_knowledge(db: Session, knowledge_dir: Path, index_path: Path) -> bool:
    """Reloads the library when files were added, changed or removed, without touching any other data."""
    on_disk = {p.relative_to(knowledge_dir).as_posix(): hashlib.sha256(p.read_text(encoding="utf-8").encode()).hexdigest()
               for p in _files(knowledge_dir)}
    loaded = dict(db.execute(select(KnowledgeDocument.path, KnowledgeDocument.sha256)).all())
    if on_disk == loaded and index_path.exists():
        return False
    ingest(db, knowledge_dir, index_path)
    return True


def ingest(db: Session, knowledge_dir: Path, index_path: Path) -> dict:
    """Rebuild the knowledge base from disk. Invalid files are reported, never silently skipped."""
    db.execute(delete(KnowledgeChunk))
    db.execute(delete(KnowledgeDocument))
    idx = sqlite3.connect(index_path)
    errors: list[str] = []
    n_docs = n_chunks = 0
    ids: list[str] = []
    texts: list[str] = []
    try:
        idx.execute("DROP TABLE IF EXISTS chunk_fts")
        idx.execute("CREATE VIRTUAL TABLE chunk_fts USING fts5("
                    "chunk_id UNINDEXED, title, heading, text, tokenize='porter unicode61')")
        for path in sorted(_files(knowledge_dir)):
            rel = path.relative_to(knowledge_dir).as_posix()
            try:
                raw = path.read_text(encoding="utf-8")
                if path.name.endswith(".kc.yaml"):
                    kd, chunks = _kc_document(path, raw)
                else:
                    meta, body = split_frontmatter(raw)
                    eff = meta["effective_date"]
                    eff = eff if isinstance(eff, date) else date.fromisoformat(str(eff))
                    kd = KnowledgeDocument(
                        doc_id=str(meta["doc_id"]), version=str(meta["version"]), title=str(meta["title"]),
                        product_line=str(meta["product_line"]), doc_type=str(meta["doc_type"]),
                        source_type=str(meta["source_type"]), status=str(meta["status"]), effective_date=eff,
                        supersedes=meta.get("supersedes"), is_synthetic=bool(meta["synthetic"]), path="",
                        sha256=hashlib.sha256(raw.encode()).hexdigest())
                    chunks = chunk_markdown(body)
            except Exception as e:
                errors.append(f"{path.name}: {e}")
                continue
            kd.path = rel
            db.add(kd)
            db.flush()
            n_docs += 1
            for i, ch in enumerate(chunks):
                chunk_id = f"{kd.doc_id}@{kd.version}#{i + 1:02d}"
                flag = contains_injection(ch.text)
                db.add(KnowledgeChunk(chunk_id=chunk_id, knowledge_document_id=kd.id, ordinal=i + 1,
                                      heading_path=ch.heading_path, text=ch.text, injection_flag=flag))
                idx.execute("INSERT INTO chunk_fts VALUES (?,?,?,?)", (chunk_id, kd.title, ch.heading_path, ch.text))
                ids.append(chunk_id)
                texts.append(f"{kd.title}. {ch.heading_path}. {ch.text}")
                n_chunks += 1
        idx.commit()
        db.commit()
    finally:
        idx.close()
    vectorised = vectors.build_index(index_path, ids, texts)
    return {"documents": n_docs, "chunks": n_chunks, "errors": errors, "vector_search": vectorised}

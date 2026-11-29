"""Optional local embeddings (fastembed, ONNX on CPU). Nothing leaves the machine.

Used only if the model has been downloaded (scripts/download_models.py); otherwise retrieval stays lexical.
"""
from __future__ import annotations

import ctypes
import hashlib
import logging
import sys
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings

log = logging.getLogger("copilot")
BATCH = 4
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "  # recommended for bge models


def available_memory_mb() -> int | None:
    """Memory Windows can still commit. None when it cannot be determined."""
    if sys.platform != "win32":
        return None

    class Status(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong) for n in ("ullTotalPhys", "ullAvailPhys", "ullTotalPageFile", "ullAvailPageFile",
                                              "ullTotalVirtual", "ullAvailVirtual", "ullAvailExtendedVirtual")]

    status = Status()
    status.dwLength = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return None
    return int(status.ullAvailPageFile // 1048576)


@lru_cache
def get_embedder():  # noqa: ANN201
    s = get_settings()
    if s.vector_search == "off" or not s.model_dir.exists():
        return None
    free = available_memory_mb()
    if s.vector_search == "auto" and free is not None and free < s.vector_min_free_mb:
        log.warning("only %s MB free: semantic search left off (set VECTOR_SEARCH=on to force)", free)
        return None
    try:
        from fastembed import TextEmbedding
        return TextEmbedding(s.embedding_model, cache_dir=str(s.model_dir), local_files_only=True, threads=1,
                             enable_cpu_mem_arena=False)
    except Exception as e:
        log.warning("embedding model unavailable, using lexical retrieval only: %s", type(e).__name__)
        return None


def _normalise(m):  # noqa: ANN001, ANN202
    import numpy as np
    return m / np.clip(np.linalg.norm(m, axis=-1, keepdims=True), 1e-9, None)


def vector_path(index_path: Path) -> Path:
    return index_path.with_suffix(".vectors.npz")


def build_index(index_path: Path, chunk_ids: list[str], texts: list[str], embedder=None) -> bool:  # noqa: ANN001
    path = vector_path(index_path)
    digest = hashlib.sha256("\x1f".join([get_settings().embedding_model, *chunk_ids, *texts]).encode()).hexdigest()
    embedder_given = embedder is not None
    embedder = embedder or get_embedder()
    if embedder is None or not texts:
        path.unlink(missing_ok=True)
        return False
    import numpy as np
    if path.exists() and not embedder_given:
        with np.load(path, allow_pickle=False) as data:
            if "digest" in data and str(data["digest"]) == digest:
                return True  # knowledge base unchanged: reuse the stored vectors
    try:
        vectors = []
        for i in range(0, len(texts), BATCH):  # small batches: the default (256) exhausts memory on laptops
            vectors.extend(embedder.embed([t[:1500] for t in texts[i:i + BATCH]]))
        partial = path.with_suffix(".partial.npz")  # write aside, then swap, so a search never reads half a file
        np.savez(partial, digest=np.array(digest), ids=np.array(chunk_ids),
                 matrix=_normalise(np.array(vectors, dtype="float32")))
        partial.replace(path)
    except Exception as e:  # semantic search is optional; never let it break ingestion or a reset
        log.warning("vector index not built, using lexical retrieval only: %s", type(e).__name__)
        path.unlink(missing_ok=True)
        return False
    return True


def ensure_index(db, index_path: Path) -> bool:  # noqa: ANN001
    """Builds the vectors for an already loaded knowledge base, e.g. one set up before the model was downloaded.

    Cheap when nothing changed: the stored vectors are matched by a digest of the passages and reused.
    """
    from sqlalchemy import select

    from app.models import KnowledgeChunk, KnowledgeDocument

    rows = db.execute(select(KnowledgeChunk.chunk_id, KnowledgeDocument.title, KnowledgeChunk.heading_path,
                             KnowledgeChunk.text).join(KnowledgeDocument).order_by(KnowledgeChunk.id)).all()
    return build_index(index_path, [r[0] for r in rows], [f"{r[1]}. {r[2]}. {r[3]}" for r in rows])


def similarities(index_path: Path, query: str, embedder=None) -> dict[str, float]:  # noqa: ANN001
    """Cosine similarity of the query to every chunk; empty when vector search is not available."""
    path = vector_path(index_path)
    embedder = embedder or get_embedder()
    if embedder is None or not path.exists():
        return {}
    import numpy as np
    try:
        with np.load(path, allow_pickle=False) as data:
            q = _normalise(np.array(next(iter(embedder.embed([QUERY_PREFIX + query]))), dtype="float32"))
            return dict(zip(data["ids"].tolist(), (data["matrix"] @ q).tolist()))
    except Exception as e:
        log.warning("semantic scoring failed: %s", type(e).__name__)
        return {}

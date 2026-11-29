"""Download the optional local embedding model (about 70 MB, once). Enables semantic search; no data is sent.

    backend\\.venv\\Scripts\\python.exe scripts\\download_models.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

from app.core.config import get_settings  # noqa: E402


def main() -> None:
    s = get_settings()
    from fastembed import TextEmbedding

    s.model_dir.mkdir(parents=True, exist_ok=True)
    print(f"Fetching {s.embedding_model} into {s.model_dir} ...")
    model = TextEmbedding(s.embedding_model, cache_dir=str(s.model_dir))
    next(iter(model.embed(["ready"])))
    print("Embedding model ready. Restart the app (or reset demo data) to build the vector index.")


if __name__ == "__main__":
    main()

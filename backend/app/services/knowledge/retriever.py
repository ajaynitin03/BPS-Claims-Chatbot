"""Metadata-aware hybrid retrieval: SQLite FTS5/BM25 plus local meaning vectors, fused, de-duplicated and gated.

Two gates, because two kinds of reader use the results:
- "strict": the passages are quoted straight to the person, so they must clearly cover what was asked. Each query
  term is weighted by rarity, so words the knowledge base has never seen count heavily against answering.
- "broad": a language model reads the passages and can say they do not answer, so casual wording is let through
  when the meaning is close enough.

A future enterprise search backend implements `Retriever.search` with the same RetrievedChunk output.
"""
from __future__ import annotations

import math
import re
import sqlite3
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import KnowledgeChunk, KnowledgeDocument
from app.services.knowledge import vectors
from app.services.knowledge.synonyms import partners

STOPWORDS = set("""a an and any are as at be been but by can could do does for from get gets had has have how i if in
into is it its long many may me might much must my of on one or our should so some take takes tell than that the
their them then there these they this those to was we were what when where which while who whom why will with would
you your about after before say says please explain give show need needs needed mean means happen happens right
make makes use used using still also further limit_ insurance policy synthetic guide""".split())
PRODUCT_HINTS = {"auto": r"\b(auto|car|vehicle|motor|collision)\b", "homeowners": r"\b(homeowners?|dwelling)\b",
                 "renters": r"\b(renters?|tenant insurance)\b", "landlord": r"\b(landlords?|rental property|loss of rents)\b",
                 "life": r"\b(life|beneficiar(?:y|ies)|death)\b"}
# Calibrated on qa_gold.yaml only (see docs/EVALUATION_REPORT.md); the held-out set is never used for tuning.
MIN_WEIGHTED_COVERAGE = 0.62
STRONG_SIMILARITY = 0.80
SIMILARITY_FLOOR = 0.66
# Broad gate: off-topic questions in qa_gold.yaml peak at 0.52 and casual insurance questions start at 0.59.
BROAD_SIMILARITY = 0.56
BROAD_COVERAGE = 0.45


@dataclass
class RetrievedChunk:
    chunk_id: str
    doc_id: str
    version: str
    title: str
    heading: str
    text: str
    product_line: str
    doc_type: str
    source_type: str
    status: str
    effective_date: str
    is_synthetic: bool
    score: float
    matched_terms: int
    coverage: float = 0.0
    similarity: float | None = None
    page: int | None = None

    def to_dict(self) -> dict:
        return asdict(self)


class Retriever(Protocol):
    def search(self, db: Session, query: str, *, product_line: str | None = None, doc_types: list[str] | None = None,
               top_k: int = 5, include_superseded: bool = False, as_of: date | None = None) -> list[RetrievedChunk]: ...


def query_terms(query: str) -> list[str]:
    terms = []
    for t in re.findall(r"[A-Za-z0-9]+", query.lower()):
        if len(t) > 1 and t not in STOPWORDS and t not in terms:
            terms.append(t)
    return terms[:16]


def _stem(t: str) -> str:
    for suf in ("ations", "ation", "ings", "ing", "ies", "es", "ed", "s"):
        if t.endswith(suf) and len(t) - len(suf) >= 3:
            return t[: -len(suf)]
    return t


def infer_product(query: str) -> str | None:
    hits = [p for p, rx in PRODUCT_HINTS.items() if re.search(rx, query, re.I)]
    return hits[0] if len(hits) == 1 else None


def _distinct(ranked: list[RetrievedChunk], top_k: int) -> list[RetrievedChunk]:
    """Skips passages that say nearly the same thing as a better-ranked one, so the top results add information."""
    chosen: list[RetrievedChunk] = []
    seen: list[set[str]] = []
    for chunk in ranked:
        words = set(re.findall(r"[a-z0-9]{4,}", chunk.text.lower()))
        if any(len(words & other) / max(1, len(words | other)) > 0.7 for other in seen):
            continue
        chosen.append(chunk)
        seen.append(words)
        if len(chosen) == top_k:
            break
    return chosen


def section_text(db: Session, chunk: RetrievedChunk, limit: int = 3600) -> str:
    """The whole section around a passage, so the model is not handed half an explanation."""
    document = chunk.chunk_id.split("#")[0]
    siblings = db.scalars(select(KnowledgeChunk).where(
        KnowledgeChunk.chunk_id.like(f"{document}#%"), KnowledgeChunk.heading_path == chunk.heading)
        .order_by(KnowledgeChunk.ordinal)).all()
    text = "\n\n".join(s.text for s in siblings)
    return text if len(text) <= limit else chunk.text


class FTSRetriever:
    def __init__(self, index_path: Path, embedder=None, min_coverage: float = MIN_WEIGHTED_COVERAGE):  # noqa: ANN001
        self.index_path = index_path
        self.embedder = embedder
        self.min_coverage = min_coverage

    def _lexical(self, terms: list[str]) -> tuple[dict[str, float], dict[str, float]]:
        """Returns ({chunk_id: bm25 score}, {term: rarity weight})."""
        # terms are [a-z0-9]+ only, then quoted, so the MATCH expression cannot be injected
        con = sqlite3.connect(self.index_path)
        try:
            rows = con.execute(
                "SELECT chunk_id, bm25(chunk_fts, 0.0, 2.0, 3.0, 1.0) FROM chunk_fts WHERE chunk_fts MATCH ? "
                "ORDER BY 2 LIMIT 200",
                (" OR ".join(f'"{w}"' for w in sorted({w for t in terms for w in {t, *partners(t)}})),)).fetchall()
            total = con.execute("SELECT count(*) FROM chunk_fts").fetchone()[0]
            weights = {}
            for t in terms:
                match = " OR ".join(f'"{w}"' for w in sorted({t, *partners(t)}))
                df = con.execute("SELECT count(*) FROM chunk_fts WHERE chunk_fts MATCH ?", (match,)).fetchone()[0]
                weights[t] = math.log((total + 1) / (df + 0.5))
        finally:
            con.close()
        return {cid: -s for cid, s in rows}, weights

    def search(self, db: Session, query: str, *, product_line: str | None = None, doc_types: list[str] | None = None,
               top_k: int = 5, include_superseded: bool = False, as_of: date | None = None,
               gate: str = "strict") -> list[RetrievedChunk]:
        terms = query_terms(query)
        if not terms or not self.index_path.exists():
            return []
        product_line = product_line or infer_product(query)
        bm25, weights = self._lexical(terms)
        sims = vectors.similarities(self.index_path, query, self.embedder)
        semantic = sorted(sims, key=sims.get, reverse=True)[:30]
        floor = BROAD_SIMILARITY if gate == "broad" else SIMILARITY_FLOOR
        candidates = set(bm25) | {c for c in semantic if sims[c] >= floor}
        if not candidates:
            return []
        pairs = db.execute(select(KnowledgeChunk, KnowledgeDocument).join(KnowledgeDocument).where(
            KnowledgeChunk.chunk_id.in_(candidates))).all()
        as_of = as_of or date.today()
        lex_rank = {c: i for i, c in enumerate(sorted(bm25, key=bm25.get, reverse=True))}
        sem_rank = {c: i for i, c in enumerate(semantic)}
        total_weight = sum(weights.values()) or 1.0
        out: list[RetrievedChunk] = []
        for ch, kd in pairs:
            if product_line and kd.product_line not in (product_line, "all"):
                continue
            if doc_types and kd.doc_type not in doc_types:
                continue
            if not include_superseded and kd.status != "approved":
                continue
            if kd.effective_date > as_of:
                continue
            hay = f"{kd.title} {ch.heading_path} {ch.text}".lower()
            heading = f"{kd.title} {ch.heading_path}".lower()
            matched = [t for t in terms if any(_stem(w) in hay for w in {t, *partners(t)})]
            coverage = sum(weights[t] for t in matched) / total_weight
            similarity = sims.get(ch.chunk_id)
            lexical_ok = len(matched) >= min(2, len(terms)) and (coverage >= 0.4 or len(matched) >= 3)
            if not lexical_ok and (similarity is None or similarity < floor):
                continue
            if sims:  # reciprocal rank fusion of the two rankings, nudged by term and heading matches
                lexical = 1 / (20 + lex_rank[ch.chunk_id]) if ch.chunk_id in lex_rank else 0.0
                meaning = 1.5 / (20 + sem_rank[ch.chunk_id]) if ch.chunk_id in sem_rank else 0.0
                in_heading = sum(1 for t in terms if _stem(t) in heading) / len(terms)
                score = (lexical + meaning) * (1.0 + 0.5 * coverage + 0.3 * in_heading)
            else:
                score = bm25.get(ch.chunk_id, 0.0) * (1.0 + len(matched) / len(terms))
            if product_line and kd.product_line == product_line:
                score *= 1.2
            out.append(RetrievedChunk(
                ch.chunk_id, kd.doc_id, kd.version, kd.title, ch.heading_path, ch.text, kd.product_line, kd.doc_type,
                kd.source_type, kd.status, kd.effective_date.isoformat(), kd.is_synthetic, round(score, 4),
                len(matched), round(coverage, 3), round(similarity, 3) if similarity is not None else None))
        out.sort(key=lambda r: (-r.score, r.chunk_id))
        # answerability gate: judged on the best evidence available for the whole question
        best_coverage = max((r.coverage for r in out), default=0.0)
        best_similarity = max((r.similarity or 0.0 for r in out), default=0.0)
        if gate == "broad":
            enough = best_similarity >= BROAD_SIMILARITY or (not sims and best_coverage >= BROAD_COVERAGE)
        else:
            enough = best_coverage >= self.min_coverage or best_similarity >= STRONG_SIMILARITY
        return _distinct(out, top_k) if enough else []

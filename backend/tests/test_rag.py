import pytest

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services.knowledge.retriever import FTSRetriever

GOLD = [  # (question, expected doc_id prefix) -- small evaluation set
    ("What is the maximum personal property limit for renters insurance?", "KB-RENT"),
    ("What documents are needed to underwrite an auto application?", "KB-AUTO"),
    ("How does the fast-track gate work?", "KB-UW"),
    ("What documents does a life insurance beneficiary claim need?", "KB-"),
    ("What is the difference between actual cash value and replacement cost?", "KB-"),
    ("What happens when evidence is missing from an underwriting file?", "KB-UW"),
    ("What is required for a renters theft claim?", "KB-"),
    ("What are the landlord referral triggers for units?", "KB-"),
    ("What is the mitigation duty after water damage?", "KB-"),
    ("How is a duplicate application detected?", "KB-UW"),
]


@pytest.fixture
def search(client):
    r = FTSRetriever(get_settings().index_path)
    with SessionLocal() as db:
        yield lambda q, **kw: r.search(db, q, **kw)


def test_retrieval_hit_rate(search):
    hits = [any(h.doc_id.startswith(prefix) for h in search(q, top_k=5)) for q, prefix in GOLD]
    rate = sum(hits) / len(hits)
    print(f"\nretrieval hit@5 = {rate:.0%}")
    assert rate >= 0.9


def test_product_filter(search):
    results = search("claim documents required", product_line="life")
    assert results and all(h.product_line in ("life", "all") for h in results)


def test_superseded_versions_excluded_by_default(search):
    q = "renters personal property limit options"
    assert {h.version for h in search(q, top_k=20) if h.doc_id == "KB-RENT-001"} == {"1.1"}
    assert "1.0" in {h.version for h in search(q, include_superseded=True, top_k=30) if h.doc_id == "KB-RENT-001"}


def test_source_attribution_metadata(search):
    h = search("renters theft claim police report")[0]
    assert h.chunk_id.startswith(h.doc_id) and h.title and h.heading and h.effective_date and h.is_synthetic


@pytest.mark.parametrize("q", ["What is the weather in Paris tomorrow?", "Recommend a recipe for chocolate cake",
                               "Who won the football world cup?", "What is the weather in Paris?"])
def test_unsupported_questions_return_nothing(search, q):
    assert search(q) == []

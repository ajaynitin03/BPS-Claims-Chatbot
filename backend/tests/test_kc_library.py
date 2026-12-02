"""The KC library: loading, search and the passages the assistant reads."""
from app.services.kc import library as kclib

KC_ID = "KC-VPP-NAR-001"


def test_kc_library_loads_without_errors():
    kc = kclib.get(KC_ID)
    assert kc and kc.numbers()[:3] == [1, 2, 3] and 21 in kc.numbers() and 11 not in kc.numbers()
    assert "Reach Us Out" in kc.step_text(14) and "Continue to Step 15" in kc.step_text(14)  # wording kept as sent
    assert len(kclib.library()) >= 4


def test_kc_search_finds_the_right_article_among_decoys():
    top = kclib.search("member number mismatch rescan")[0]
    assert top["kc_id"] == KC_ID and top["snippet"].startswith("Step 7")
    assert {h["kc_id"] for h in kclib.search("renewal")} >= {KC_ID, "KC-AO-NAR-003"}
    assert kclib.search("zzzz nothing") == []


def test_kc_chunks_give_one_passage_per_step_and_screen():
    chunks = dict(kclib.chunks(kclib.get(KC_ID)))
    assert "Step 7" in chunks and "Member Number does not match" in chunks["Step 7"]
    assert any(h.startswith("Conversant") and "Internal" in t for h, t in chunks.items())
    assert not any("Screen " in h or "Screen " in t for h, t in chunks.items())  # people do not know screen numbers

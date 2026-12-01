"""Adding and updating KCs from the browser: checks, safe saving, version history."""
import io
import shutil
from pathlib import Path

import pytest
import yaml

from app.core.config import get_settings
from app.services.kc import library as kclib
from tests.conftest import headers

NAR = Path(__file__).resolve().parents[2] / "knowledge_base" / "kc" / "vpp_nar_renewal.kc.yaml"
KC_ID = "KC-VPP-NAR-001"


@pytest.fixture()
def sandbox(client, monkeypatch, tmp_path):
    """A throw-away copy of the knowledge base, so a test never changes the real articles."""
    from app.db.session import SessionLocal
    from app.services.knowledge import ingest
    from app.services.simulator import config

    settings = get_settings()
    real = settings.knowledge_dir
    copy = tmp_path / "knowledge_base"
    shutil.copytree(real, copy)
    monkeypatch.setattr(settings, "knowledge_dir", copy)
    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")
    kclib.reload_library()
    config.reload()
    yield copy
    monkeypatch.undo()
    kclib.reload_library()
    config.reload()
    with SessionLocal() as db:
        ingest.ingest(db, real, settings.index_path)


def article(**changes):
    data = yaml.safe_load(NAR.read_text(encoding="utf-8"))
    data.update(changes)
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def post(client, path, body, user="supervisor.demo"):
    return client.post(path, json=body, headers=headers(user))


def test_only_supervisors_can_check_or_import(client, sandbox):
    body = {"filename": "a.kc.yaml", "content": article()}
    for path in ("/api/kc/validate", "/api/kc/import"):
        assert post(client, path, body, "trainee.demo").status_code == 403
        assert post(client, path, body, "processor.demo").status_code == 403


def test_a_clean_new_article_is_accepted_and_becomes_searchable(client, sandbox):
    content = article(kc_id="KC-TEST-777", title="Test article about zebra crossings", version="1.0")
    report = post(client, "/api/kc/validate", {"filename": "t.kc.yaml", "content": content}).json()
    assert report["ok"] and report["info"]["steps"] > 5 and not report["info"]["replaces"]
    saved = post(client, "/api/kc/import", {"filename": "t.kc.yaml", "content": content})
    assert saved.status_code == 200 and (sandbox / "kc" / "kc-test-777.kc.yaml").is_file()
    hits = client.get("/api/kc/search?q=zebra", headers=headers("trainee.demo")).json()["results"]
    assert hits and hits[0]["kc_id"] == "KC-TEST-777"


def test_problems_are_reported_and_nothing_is_saved(client, sandbox):
    bad_yaml = post(client, "/api/kc/validate", {"filename": "a.kc.yaml", "content": "kc_id: [oops"}).json()
    assert not bad_yaml["ok"] and "YAML" in bad_yaml["errors"][0]
    same = post(client, "/api/kc/validate", {"filename": "a.kc.yaml", "content": article()}).json()
    assert not same["ok"] and "already exists" in same["errors"][0] and same["info"]["replaces"]
    broken = yaml.safe_load(article(kc_id="KC-TEST-778", version="1.0"))
    broken["steps"][6]["branches"][0]["continue_to"] = 99
    out = post(client, "/api/kc/validate", {"filename": "a.kc.yaml", "content": yaml.safe_dump(broken, sort_keys=False)}).json()
    assert not out["ok"] and "Step 99" in " ".join(out["errors"])
    refused = post(client, "/api/kc/import", {"filename": "a.kc.yaml", "content": "kc_id: [oops"})
    assert refused.status_code == 422 and not (sandbox / "kc" / "kc-test-778.kc.yaml").exists()


def test_an_update_that_the_simulator_cannot_follow_is_refused(client, sandbox):
    data = yaml.safe_load(article(version="1.1"))
    data["steps"] = [s for s in data["steps"] if s["step"] != 21]
    report = post(client, "/api/kc/validate", {"filename": "n.kc.yaml", "content": yaml.safe_dump(data, sort_keys=False)}).json()
    assert not report["ok"] and any("simulator answer key" in e for e in report["errors"])


def test_a_new_version_keeps_the_old_one_and_shows_what_changed(client, sandbox):
    data = yaml.safe_load(article(version="1.1"))
    data["steps"][0]["text"] = "Open EWL and sign in."
    content = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    assert post(client, "/api/kc/import", {"filename": "n.kc.yaml", "content": content}).status_code == 200
    assert kclib.get(KC_ID).version == "1.1"
    h = headers("trainee.demo")
    assert client.get(f"/api/kc/{KC_ID}/versions", headers=h).json()["versions"] == ["1.0", "1.1"]
    d = client.get(f"/api/kc/{KC_ID}/diff?a=1.0&b=1.1", headers=h).json()
    assert [(c["step"], c["change"]) for c in d["steps"]] == [(1, "changed")]
    assert d["steps"][0]["before"] == "Open EWL." and d["steps"][0]["after"] == "Open EWL and sign in."
    assert client.get(f"/api/kc/{KC_ID}/diff?a=1.0&b=9.9", headers=h).status_code == 404


def test_markdown_articles_need_frontmatter_and_sections(client, sandbox):
    no_front = post(client, "/api/kc/validate", {"filename": "a.md", "content": "# Hello\n\n## Step 1\nDo it."}).json()
    assert not no_front["ok"] and "frontmatter" in no_front["errors"][0]
    md = ("---\ndoc_id: KC-MD-001\ntitle: Markdown guide\nproduct_line: homeowners\ndoc_type: kc\nsource_type: kc\n"
          "version: \"1.0\"\neffective_date: 2026-12-01\nstatus: approved\nsynthetic: true\n---\n\n# Markdown guide\n\n"
          "## Step 1\nOpen the quokka tool.\n")
    ok = post(client, "/api/kc/validate", {"filename": "a.md", "content": md}).json()
    assert ok["ok"] and ok["info"]["kind"] == "md"
    assert post(client, "/api/kc/import", {"filename": "a.md", "content": md}).status_code == 200
    assert (sandbox / "imported" / "kc-md-001.md").is_file()


def test_a_word_file_becomes_a_markdown_draft(client, sandbox):
    from docx import Document
    doc = Document()
    doc.add_heading("Quokka handling", 1)
    doc.add_heading("Step 1", 2)
    doc.add_paragraph("Open the tool.")
    buf = io.BytesIO()
    doc.save(buf)
    files = {"file": ("quokka.docx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
    r = client.post("/api/kc/convert", files=files, headers=headers("supervisor.demo"))
    assert r.status_code == 200 and "## Step 1" in r.json()["markdown"] and "title: Quokka handling" in r.json()["markdown"]
    bad = client.post("/api/kc/convert", files={"file": ("x.docx", b"not a zip", "application/octet-stream")},
                      headers=headers("supervisor.demo"))
    assert bad.status_code == 422

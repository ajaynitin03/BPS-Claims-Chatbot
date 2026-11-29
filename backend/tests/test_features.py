"""Sign-in, governance, documents, jobs, audit chain, analysis tools and platform checks."""
import io
import json
import sys
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import AuditLog, EvidenceRequest, User, utcnow
from app.services import jobs
from app.services.audit import verify_chain
from tests.conftest import CSRF, headers

MB = 1024 * 1024
LEASE = ["Document Type: Lease Agreement", "Tenant Name: Marlow Illustra", "Rental Address: 128 Maple Way",
         "Lease Start: 2026-01-01"]


def get(client, url, user="processor.demo"):
    return client.get(url, headers=headers(user)).json()


def post(client, url, body=None, user="processor.demo"):
    return client.post(url, json=body, headers=headers(user))


# ---------------------------------------------------------------- authentication
def test_password_login_cookie_and_logout(client):
    bad = client.post("/api/auth/login", json={"username": "underwriter.demo", "password": "nope"}, headers=CSRF)
    assert bad.status_code == 401
    r = client.post("/api/auth/login", headers=CSRF,
                    json={"username": "underwriter.demo", "password": "Synthetic-Demo-2026"})
    assert r.status_code == 200 and "httponly" in r.headers["set-cookie"].lower()
    assert "samesite=strict" in r.headers["set-cookie"].lower()
    assert client.get("/api/auth/me").json()["authority_level"] == 1  # cookie session
    client.post("/api/auth/logout", headers=CSRF)
    assert client.get("/api/auth/me").status_code == 401


def test_account_locks_after_repeated_failures(client):
    for _ in range(5):
        client.post("/api/auth/login", json={"username": "admin.demo", "password": "wrong"}, headers=CSRF)
    r = client.post("/api/auth/login", json={"username": "admin.demo", "password": "Synthetic-Demo-2026"}, headers=CSRF)
    assert r.status_code == 401 and "Too many" in r.json()["detail"]
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username == "admin.demo"))
        user.locked_until = None
        db.commit()


def test_passwords_and_tokens_are_not_stored_in_clear(client):
    with SessionLocal() as db:
        assert all(u.password_hash.startswith("scrypt$") and "Synthetic" not in u.password_hash
                   for u in db.scalars(select(User)))


# ---------------------------------------------------------------- two-person approval
def find(client, status):
    return get(client, f"/api/applications?status={status}&page_size=5")["items"][0]["application_number"]


def test_override_needs_a_different_senior_approver(client):
    n = find(client, "AWAITING_EVIDENCE")
    body = {"action": "approve_simulated", "reason_code": "R07", "comment": "Proposing override."}
    r = post(client, f"/api/applications/{n}/review", body, "supervisor.demo")
    assert r.status_code == 200 and r.json()["status"] == "PENDING_SECOND_APPROVAL"
    rid = r.json()["approval_id"]
    ok = {"approve": True, "comment": "Checked."}
    assert post(client, f"/api/approvals/{rid}/decide", ok, "supervisor.demo").status_code == 403  # own request
    assert post(client, f"/api/approvals/{rid}/decide", ok, "senior.demo").status_code == 403  # level 2
    assert post(client, f"/api/applications/{n}/run").status_code == 409  # frozen while pending
    assert post(client, f"/api/applications/{n}/review", body, "senior.demo").status_code == 409


def test_decline_proposal_then_second_approval(client):
    seeded = get(client, "/api/approvals")["items"]
    req = next(r for r in seeded if r["proposed_by"] == "underwriter.demo")
    out = post(client, f"/api/approvals/{req['id']}/decide", {"approve": True, "comment": "Agreed."},
               "supervisor.demo").json()
    assert out["status"] == "HUMAN_DECLINED_SIMULATED"
    detail = get(client, f"/api/applications/{req['application_number']}")
    assert "underwriter.demo + supervisor.demo" in [d["decided_by"] for d in detail["decisions"]]


def test_pending_approval_expires_when_evidence_changes(client):
    n = find(client, "HUMAN_REVIEW")
    r = post(client, f"/api/applications/{n}/review",
             {"action": "decline_simulated", "reason_code": "R04", "comment": "Propose decline."}, "senior.demo")
    rid = r.json()["approval_id"]
    client.patch(f"/api/applications/{n}/fields", headers=headers(),
                 json={"path": "risk.note", "value": "x", "reason_code": "R00", "comment": "Changed data."})
    r = post(client, f"/api/approvals/{rid}/decide", {"approve": True, "comment": "Agreed."}, "supervisor.demo")
    assert r.status_code == 409 and "expired" in r.json()["detail"]


# ---------------------------------------------------------------- evidence follow-up
def test_evidence_request_deadlines_and_states(client):
    open_items = get(client, "/api/evidence-requests")["items"]
    assert {"on_track", "reminder_due", "overdue"} <= {i["state"] for i in open_items}
    n = find(client, "AWAITING_EVIDENCE")
    r = post(client, f"/api/applications/{n}/review",
             {"action": "request_information", "reason_code": "R07", "comment": "Please send."}).json()
    assert r["status"] == "INFORMATION_REQUESTED" and r["draft_message"]["sent"] is False
    assert r["due_date"] == (utcnow().date() + timedelta(days=14)).isoformat()
    with SessionLocal() as db:
        assert db.scalar(select(EvidenceRequest).order_by(EvidenceRequest.id.desc())).status == "open"


# ---------------------------------------------------------------- analysis tools
def test_simulation_changes_nothing(client):
    n = "APP-DEMO-01"
    before = get(client, f"/api/applications/{n}")
    r = post(client, f"/api/applications/{n}/simulate",
             {"changes": {"exposure.vehicle_value": 150000}}).json()
    assert r["simulation"] and not r["terminated_early"] and r["final_status"] == "HUMAN_REVIEW"
    r = post(client, f"/api/applications/{n}/simulate", {"changes": {}}).json()
    assert r["final_status"] == "SIMULATED_FAST_TRACK_PASS"
    r = post(client, f"/api/applications/{n}/simulate", {"ignore_documents": ["drivers_license"]}).json()
    assert r["final_status"] == "AWAITING_EVIDENCE"
    after = get(client, f"/api/applications/{n}")
    assert (after["version"], after["data"], after["runs"]) == (before["version"], before["data"], before["runs"])
    assert post(client, f"/api/applications/{n}/simulate", {"changes": {"applicant.email": "x"}}).status_code == 400


def test_duplicate_pair_comparison(client, synthetic_apps):
    n = next(a.application_number for a in synthetic_apps if a.archetype == "duplicate")
    pairs = get(client, f"/api/applications/{n}/duplicates")["pairs"]
    assert pairs and any(not f["same"] for f in pairs[0]["fields"])
    assert any(f["same"] and f["field"] == "applicant.date_of_birth" for f in pairs[0]["fields"])


def test_second_look_and_draft_note_are_advisory(client):
    post(client, "/api/applications/APP-DEMO-04/run")
    before = get(client, "/api/applications/APP-DEMO-04")["status"]
    look = post(client, "/api/applications/APP-DEMO-04/second-look").json()
    note = post(client, "/api/applications/APP-DEMO-04/draft-note").json()
    assert "observations" in look and "Reviewer assessment" in note["body"]
    assert get(client, "/api/applications/APP-DEMO-04")["status"] == before


# ---------------------------------------------------------------- documents
def render_png(lines):
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (1000, 80 + 60 * len(lines)), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 32)
    for i, line in enumerate(lines):
        draw.text((40, 40 + i * 60), line, fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return img, buf.getvalue()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows OCR")
def test_ocr_image_and_scanned_pdf():
    from app.services.documents.ocr import ocr_available
    from app.services.documents.parser import parse_document

    if not ocr_available():
        pytest.skip("no OCR language pack")
    img, png = render_png(LEASE)
    parsed = parse_document("scan.png", png, 5 * MB)
    assert parsed.method == "ocr" and parsed.detected_doc_type == "lease_agreement"
    assert parsed.fields["tenant_name"] == "Marlow Illustra" and parsed.confidence < 0.8
    pdf = io.BytesIO()
    img.save(pdf, "PDF")
    parsed = parse_document("scan.pdf", pdf.getvalue(), 5 * MB)
    assert parsed.method == "ocr" and parsed.fields["tenant_name"] == "Marlow Illustra"


def test_ocr_vin_repair_is_limited_to_impossible_characters():
    from app.services.documents.parser import repair_ocr_fields

    assert repair_ocr_fields({"vin": "SYNI BMA2OQ", "name": "Io"}) == {"vin": "SYN1BMA200", "name": "Io"}


def test_docx_extraction():
    from docx import Document

    from app.services.documents.parser import parse_document

    doc = Document()
    doc.add_paragraph("Document Type: Lease Agreement")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = "Tenant Name", "Marlow Illustra"
    buf = io.BytesIO()
    doc.save(buf)
    parsed = parse_document("lease.docx", buf.getvalue(), 5 * MB)
    assert parsed.fields == {"document_type": "Lease Agreement", "tenant_name": "Marlow Illustra"}


def test_expired_document_is_pending_not_adverse(client, synthetic_apps):
    n = next(a.application_number for a in synthetic_apps if a.archetype == "expired_document")
    run = post(client, f"/api/applications/{n}/run").json()
    s12 = next(e for e in run["executions"] if e["scenario_id"] == "S12")
    assert run["final_status"] == "AWAITING_EVIDENCE" and s12["rule_id"] == "UW-S12-R2"
    assert "expired" in s12["reason"]
    assert post(client, f"/api/runs/{run['id']}/replay").json()["reproducible"]


def test_malware_scanner_outcomes(client, monkeypatch):
    from app.services.documents import scan

    monkeypatch.setattr(get_settings(), "malware_scan", "auto")
    monkeypatch.setattr(scan, "MPCMD", type("P", (), {"exists": lambda self: True, "__str__": lambda self: "mp"})())

    def runner(code, out=""):
        return lambda *a, **k: type("R", (), {"returncode": code, "stdout": out})()

    assert scan.scan_bytes(b"x", ".txt", runner(0)) == "clean"

    with pytest.raises(scan.MalwareDetected):
        scan.scan_bytes(b"x", ".txt", runner(2, "Scan found 1 threats."))
    assert scan.scan_bytes(b"x", ".txt", runner(1)) == "unavailable"
    monkeypatch.setattr(get_settings(), "malware_scan", "required")
    with pytest.raises(scan.ScanUnavailable):
        scan.scan_bytes(b"x", ".txt", runner(1))


def test_original_file_download_is_sandboxed(client):
    doc = get(client, "/api/applications/APP-DEMO-01")["documents"][0]
    r = client.get(f"/api/documents/{doc['document_ref']}/file", headers=headers())
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    assert "sandbox" in r.headers["content-security-policy"]


# ---------------------------------------------------------------- jobs, audit, platform
def test_batch_job_processes_waiting_files(client):
    job = post(client, "/api/jobs/batch-evaluate").json()
    assert job["status"] == "queued"
    again = post(client, "/api/jobs/batch-evaluate").json()
    assert again["id"] == job["id"]  # de-duplicated
    jobs.run_pending()
    done = get(client, f"/api/jobs/{job['id']}")
    assert done["status"] == "succeeded" and done["progress"] == done["total"] > 0 and not done["result"]["failed"]
    assert get(client, "/api/applications/APP-DEMO-02")["runs"] == []  # demo files are left for the presenter


def test_audit_chain_detects_tampering(client):
    assert get(client, "/api/audit/verify")["intact"]
    with SessionLocal() as db:
        row = db.scalar(select(AuditLog).where(AuditLog.action == "WORKFLOW_EXECUTED").limit(1))
        original = row.actor
        row.actor = "someone.else"
        db.commit()
        broken = verify_chain(db)
        assert not broken["intact"] and broken["first_broken_id"] == row.id
        row.actor = original
        db.commit()
        assert verify_chain(db)["intact"]


def test_reset_archives_the_audit_trail(client):
    r = post(client, "/api/admin/reset", user="supervisor.demo")
    assert r.status_code == 200
    client.cookies.clear()
    archives = list(get_settings().audit_archive_dir.glob("audit-*.jsonl"))
    assert archives and json.loads(archives[-1].read_text(encoding="utf-8").splitlines()[0])["entry_hash"]
    assert get(client, "/api/audit/verify")["intact"]


def test_retention_purge_and_system_status(client):
    assert post(client, "/api/admin/retention-purge").status_code == 403
    assert "cache_entries_deleted" in post(client, "/api/admin/retention-purge", user="supervisor.demo").json()
    status = get(client, "/api/system")
    assert status["vector_search"] is False and status["ai"]["mode"] == "local"


def test_backend_serves_built_ui_with_security_headers(client):
    if not (get_settings().frontend_dist / "index.html").exists():
        pytest.skip("frontend not built")
    r = client.get("/applications/APP-DEMO-01")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store" and "did not run the app" in r.text
    assert client.get("/api/does-not-exist", headers=headers()).status_code == 404
    assert "root" not in client.get("/%2e%2e/%2e%2e/.env").text.replace('id="root"', "")


def test_knowledge_base_states_every_configured_threshold(client, registry):
    findings = get(client, "/api/rules")["consistency"]
    assert len(findings) >= 15
    assert not [f for f in findings if not f["present"]]


def test_consistency_check_catches_drift(registry, tmp_path):
    from app.services.knowledge import consistency

    findings = consistency.check(registry, tmp_path)  # empty knowledge base
    assert findings and not any(f.present for f in findings)


def test_migrations_match_models(client):
    from alembic import command

    from app.db.session import _alembic_config, get_engine

    with get_engine().connect() as connection:
        cfg = _alembic_config()
        cfg.attributes["connection"] = connection
        command.check(cfg)


def test_vector_fusion_with_stub_embedder(client, tmp_path):
    import sqlite3

    import numpy as np

    from app.services.knowledge import vectors
    from app.services.knowledge.retriever import FTSRetriever

    class Embedder:
        def embed(self, texts):
            for t in texts:
                yield np.array([1.0, 0.0] if "theft" in t.lower() else [0.0, 1.0])

    src = get_settings().index_path
    index = tmp_path / "idx.sqlite"
    index.write_bytes(src.read_bytes())
    con = sqlite3.connect(index)
    rows = con.execute("SELECT chunk_id, text FROM chunk_fts").fetchall()
    con.close()
    assert vectors.build_index(index, [r[0] for r in rows], [r[1] for r in rows], Embedder())
    with SessionLocal() as db:
        hits = FTSRetriever(index, embedder=Embedder()).search(db, "burglary theft", top_k=5)
    assert hits and hits[0].similarity is not None and "theft" in hits[0].text.lower()


def test_meaning_index_is_built_for_an_already_loaded_knowledge_base(client, tmp_path, monkeypatch):
    import numpy as np

    from app.db.session import SessionLocal
    from app.services.knowledge import vectors

    class Embedder:
        def __init__(self):
            self.calls = 0

        def embed(self, texts):
            self.calls += 1
            return [np.ones(3, dtype="float32") for _ in texts]

    embedder = Embedder()
    monkeypatch.setattr(vectors, "get_embedder", lambda: embedder)
    index = tmp_path / "index.sqlite"
    with SessionLocal() as db:
        assert vectors.ensure_index(db, index) and vectors.vector_path(index).exists()
        first = embedder.calls
        assert first > 0 and vectors.ensure_index(db, index) and embedder.calls == first  # unchanged: reused


def test_broad_check_lets_casual_wording_through_only_when_meaning_is_close(client, monkeypatch):
    from app.core.config import get_settings
    from app.db.session import SessionLocal
    from app.services.knowledge import retriever

    with SessionLocal() as db:
        from sqlalchemy import select

        from app.models import KnowledgeChunk
        chunk = db.scalar(select(KnowledgeChunk.chunk_id).where(KnowledgeChunk.chunk_id.like("%@%")))
        search = retriever.FTSRetriever(get_settings().index_path)
        for similarity, expected in ((0.60, True), (0.40, False)):
            monkeypatch.setattr(retriever.vectors, "similarities", lambda *a, s=similarity, **k: {chunk: s})
            assert bool(search.search(db, "zzgrommet qqfizz", gate="broad", include_superseded=True)) is expected
            assert not search.search(db, "zzgrommet qqfizz", gate="strict", include_superseded=True)


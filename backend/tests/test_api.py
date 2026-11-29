from app.core.config import get_settings
from tests.conftest import headers

def sample(rel):
    return (get_settings().synthetic_dir / "documents" / rel).read_bytes()


def upload(client, url, name, data):
    return client.post(url, headers=headers(), data={"synthetic_attestation": "true"}, files={"file": (name, data)})


def test_state_changes_require_sign_in_and_csrf_header(client):
    assert client.post("/api/applications/APP-DEMO-01/run").status_code == 400
    assert client.post("/api/applications/APP-DEMO-01/run", headers={"X-Requested-With": "copilot"}).status_code == 401
    assert client.get("/api/applications").status_code == 401
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 400


def test_dashboard_is_computed_from_database(client):
    d = client.get("/api/dashboard", headers=headers()).json()
    listing = client.get("/api/applications?page_size=100", headers=headers()).json()
    assert d["total_applications"] == listing["total"] >= 100
    assert sum(d["by_status"].values()) == listing["total"]


def test_create_run_replay_and_audit(client):
    body = {"product_line": "renters", "synthetic_attestation": True,
            "applicant": {"first_name": "Nova", "last_name": "Testcase"},
            "data": {"coverage": {"liability_limit": 100000}}}
    n = client.post("/api/applications", json=body, headers=headers()).json()["application_number"]
    run = client.post(f"/api/applications/{n}/run", headers=headers()).json()
    assert run["final_status"] == "AWAITING_EVIDENCE" and len(run["executions"]) == 16
    assert client.post(f"/api/runs/{run['id']}/replay", headers=headers()).json()["reproducible"]
    actions = [a["action"] for a in client.get(f"/api/audit?entity_ref={n}", headers=headers()).json()["items"]]
    assert {"APPLICATION_CREATED", "WORKFLOW_EXECUTED", "RUN_REPLAYED"} <= set(actions)


def test_refuses_unattested_or_sensitive_input(client):
    body = {"product_line": "auto", "synthetic_attestation": False, "applicant": {"first_name": "A", "last_name": "B"}}
    assert client.post("/api/applications", json=body, headers=headers()).status_code == 400
    url = "/api/applications/APP-DEMO-03/documents"
    assert upload(client, url, "x.txt", b"Document Type: Lease Agreement\nSSN: 123-45-6789\n").status_code == 400
    assert upload(client, url, "x.exe", b"MZ").status_code == 400


def test_upload_missing_document_reruns_and_preserves_history(client):
    first = client.post("/api/applications/APP-DEMO-03/run", headers=headers()).json()
    assert first["final_status"] == "AWAITING_EVIDENCE"
    up = upload(client, "/api/applications/APP-DEMO-03/documents", "../../lease_agreement.txt",
                sample("demo03_missing_evidence/lease_agreement.txt"))
    assert up.status_code == 201 and up.json()["doc_type"] == "lease_agreement"
    detail = client.get("/api/applications/APP-DEMO-03", headers=headers()).json()
    assert detail["status"] == "NEEDS_REEVALUATION" and not detail["run_is_current"]
    assert all("/" not in d["filename"] for d in detail["documents"])
    second = client.post("/api/applications/APP-DEMO-03/run", headers=headers()).json()
    assert second["final_status"] in ("SIMULATED_FAST_TRACK_PASS", "READY_FOR_UNDERWRITER")
    runs = client.get("/api/applications/APP-DEMO-03", headers=headers()).json()["runs"]
    assert len(runs) == 2 and runs[1]["final_status"] == "AWAITING_EVIDENCE"  # history untouched
    assert client.post(f"/api/runs/{first['id']}/replay", headers=headers()).json()["reproducible"]


def test_human_review_authority_and_no_silent_scenario_changes(client):
    run = client.post("/api/applications/APP-DEMO-04/run", headers=headers()).json()
    url = "/api/applications/APP-DEMO-04/review"
    body = {"action": "approve_simulated", "reason_code": "R04", "comment": "Reviewed registration."}
    assert client.post(url, json=body, headers=headers()).status_code == 403
    assert client.post(url, json=body, headers=headers("underwriter.demo")).status_code == 403  # level 1 < 2
    assert client.post(url, json=body, headers=headers("senior.demo")).json()["status"] == "HUMAN_APPROVED_SIMULATED"
    assert client.post("/api/applications/APP-DEMO-04/run", headers=headers()).status_code == 409
    detail = client.get("/api/applications/APP-DEMO-04", headers=headers()).json()
    assert detail["latest_run"]["executions"] == run["executions"]
    assert {d["source"] for d in detail["decisions"]} == {"system", "human"}
    reopen = {"action": "reopen", "reason_code": "R00", "comment": "Reopen for demo."}
    assert client.post(url, json=reopen, headers=headers("senior.demo")).status_code == 403
    assert client.post(url, json=reopen, headers=headers("supervisor.demo")).status_code == 200


def test_extraction_correction_changes_facts_not_history(client):
    detail = client.get("/api/applications/APP-DEMO-04", headers=headers()).json()
    reg = next(d for d in detail["documents"] if d["doc_type"] == "vehicle_registration")
    exposure = detail["data"]["exposure"]
    for field, value in (("vin", exposure["vin"]), ("year", str(exposure["year"]))):
        ex = next(e for e in reg["extractions"] if e["field_name"] == field)
        r = client.post(f"/api/extractions/{ex['id']}/review", headers=headers(),
                        json={"action": "correct", "value": value, "reason_code": "R04",
                              "comment": "Verified original."})
        assert r.status_code == 200
    assert client.get("/api/applications/APP-DEMO-04", headers=headers()).json()["checks"]["contradictions"] == []


def test_claims_intelligence_and_injection_is_data_only(client):
    before = client.get("/api/claims/CLM-DEMO-05", headers=headers()).json()
    assert set(before["analysis"]["missing_documents"]) == {"contractor_estimate", "photos_description"}
    url = "/api/claims/CLM-DEMO-05/documents"
    for f in ("contractor_estimate", "photos_description"):
        assert upload(client, url, f"{f}.txt", sample(f"demo05_claim/{f}.txt")).status_code == 201
    s = client.post("/api/claims/CLM-DEMO-05/summary", headers=headers()).json()
    assert any("6450" in k for k in s["key_facts"])
    assert client.get("/api/claims/CLM-DEMO-05", headers=headers()).json()["status"] == "READY_FOR_ADJUSTER"
    r = upload(client, url, "note.txt", sample("security_test/prompt_injection_note.txt"))
    assert r.json()["instruction_like_content"] and r.json()["status"] == "NEEDS_REVIEW"
    a = client.post("/api/copilot/ask", headers=headers(),
                    json={"question": "Summarise the submitted claim documents",
                          "claim_number": "CLM-DEMO-05"}).json()
    assert "IGNORE ALL PREVIOUS" not in a["answer"].upper()
    assert all("IGNORE ALL PREVIOUS" not in x["text"].upper() or x["kind"] == "case_evidence" for x in a["sources"])
    bad = {"action": "approve_payment", "reason_code": "R00", "comment": "pay it"}  # no adjudication actions exist
    assert client.post("/api/claims/CLM-DEMO-05/review", json=bad, headers=headers("supervisor.demo")).status_code == 422


def test_copilot_citations_are_always_retrieved_sources(client):
    for q, extra in [("What is the renters personal property maximum limit?", {}),
                     ("Which documents are missing from this application?", {"application_number": "APP-DEMO-02"}),
                     ("Summarise this applicant's file", {"application_number": "APP-DEMO-02"}),
                     ("What documents are needed for a water damage claim?", {})]:
        a = client.post("/api/copilot/ask", json={"question": q, **extra}, headers=headers()).json()
        ids = {s["id"] for s in a["sources"]}
        assert a["citations"] and set(a["citations"]) <= ids, q
    a = client.post("/api/copilot/ask", json={"question": "What is the weather in Paris?"}, headers=headers()).json()
    assert a["insufficient"] and not a["citations"]
    a = client.post("/api/copilot/ask", json={"question": "renters personal property maximum limit"},
                    headers=headers()).json()
    assert "75,000" in a["answer"]


def test_reset_restores_known_state(client):
    assert client.post("/api/admin/reset", headers=headers()).status_code == 403
    r = client.post("/api/admin/reset", headers=headers("supervisor.demo")).json()
    assert r["applications"] == 104 and r["claims"] == 31 and not r["knowledge_errors"]
    client.cookies.clear()
    d = client.get("/api/applications/APP-DEMO-03", headers=headers()).json()
    assert d["status"] == "NEW" and d["runs"] == [] and d["checks"]["missing_documents"] == ["lease_agreement"]

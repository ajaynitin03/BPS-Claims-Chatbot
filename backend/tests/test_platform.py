"""Sign-in, audit chain, reset, retention, malware scan, the served UI and migrations."""
import json

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import AuditLog, User
from app.services.audit import verify_chain
from tests.conftest import CSRF, headers


def get(client, url, user="processor.demo"):
    return client.get(url, headers=headers(user)).json()


def post(client, url, body=None, user="processor.demo"):
    return client.post(url, json=body, headers=headers(user))


# ---------------------------------------------------------------- authentication
def test_state_changes_need_sign_in_and_the_csrf_header(client):
    assert client.post("/api/chat/conversations", json={}).status_code == 400  # no CSRF header
    assert client.post("/api/chat/conversations", json={}, headers=CSRF).status_code == 401  # not signed in
    assert client.get("/api/health").json()["status"] == "ok"


def test_password_login_cookie_and_logout(client):
    bad = client.post("/api/auth/login", json={"username": "underwriter.demo", "password": "nope"}, headers=CSRF)
    assert bad.status_code == 401
    r = client.post("/api/auth/login", headers=CSRF,
                    json={"username": "underwriter.demo", "password": "Synthetic-Demo-2026"})
    assert r.status_code == 200 and "httponly" in r.headers["set-cookie"].lower()
    assert "samesite=strict" in r.headers["set-cookie"].lower()
    assert client.get("/api/auth/me").json()["role"] == "underwriter"  # cookie session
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


def test_only_kc_things_are_left_in_the_api(client):
    h = headers("supervisor.demo")
    meta = client.get("/api/meta", headers=h).json()
    assert {u["username"] for u in meta["users"]} >= {"trainee.demo", "supervisor.demo"}
    assert "products" not in meta and "claim_types" not in meta
    for gone in ("/api/applications", "/api/claims", "/api/dashboard", "/api/rules", "/api/worksheets",
                 "/api/attention", "/api/jobs/1"):
        assert client.get(gone, headers=h).status_code == 404, gone


def test_the_knowledge_base_holds_only_kcs(client):
    docs = get(client, "/api/knowledge")
    assert docs and {d["doc_type"] for d in docs} == {"kc"}
    assert {d["doc_id"] for d in docs if d["status"] == "approved"} == {"KC-VPP-NAR-001"}


# ---------------------------------------------------------------- uploads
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


# ---------------------------------------------------------------- audit, reset, retention
def test_audit_chain_detects_tampering(client):
    get(client, "/api/knowledge")
    assert get(client, "/api/audit/verify", user="supervisor.demo")["intact"]
    with SessionLocal() as db:
        row = db.scalar(select(AuditLog).where(AuditLog.action == "DEMO_DATA_RESET").limit(1))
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
    assert r.status_code == 200 and r.json()["knowledge_documents"] == 4
    client.cookies.clear()
    archives = list(get_settings().audit_archive_dir.glob("audit-*.jsonl"))
    assert archives and json.loads(archives[-1].read_text(encoding="utf-8").splitlines()[0])["entry_hash"]
    assert get(client, "/api/audit/verify", user="supervisor.demo")["intact"]


def test_retention_purge_and_system_status(client):
    assert post(client, "/api/admin/retention-purge").status_code == 403
    assert "cache_entries_deleted" in post(client, "/api/admin/retention-purge", user="supervisor.demo").json()
    status = get(client, "/api/system")
    assert status["vector_search"] is False and status["ai"]["mode"] == "local"


# ---------------------------------------------------------------- the served UI and the schema
def test_backend_serves_built_ui_with_security_headers(client):
    if not (get_settings().frontend_dist / "index.html").exists():
        pytest.skip("frontend not built")
    r = client.get("/simulator")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store" and "did not run the app" in r.text
    assert client.get("/api/does-not-exist", headers=headers()).status_code == 404
    assert "root" not in client.get("/%2e%2e/%2e%2e/.env").text.replace('id="root"', "")


def test_migrations_match_models(client):
    from alembic import command

    from app.db.session import _alembic_config, get_engine

    with get_engine().connect() as connection:
        cfg = _alembic_config()
        cfg.attributes["connection"] = connection
        command.check(cfg)


def test_the_cleanup_migration_upgrades_an_old_database(tmp_path):
    """A database made by the 0001-0004 schema (SOP, claims, applications) loses the old tables and keeps its data."""
    import sqlalchemy as sa
    from alembic import command

    from app.db.session import _alembic_config

    url = f"sqlite:///{tmp_path / 'old.db'}"
    engine = sa.create_engine(url)
    with engine.connect() as connection:
        cfg = _alembic_config()
        cfg.attributes["connection"] = connection
        command.upgrade(cfg, "0004")
        connection.execute(sa.text("INSERT INTO users (username, display_name, role, authority_level, password_hash,"
                                   " failed_attempts, is_synthetic) VALUES ('old.user','Old','processor',2,'x',0,1)"))
        connection.commit()
        before = set(sa.inspect(connection).get_table_names())
        assert {"applications", "claims", "worksheets", "jobs"} <= before
        command.upgrade(cfg, "head")
        after = sa.inspect(connection)
        assert not ({"applications", "claims", "worksheets", "jobs", "workflow_runs"} & set(after.get_table_names()))
        assert "authority_level" not in {c["name"] for c in after.get_columns("users")}
        assert connection.execute(sa.text("SELECT username FROM users")).scalar() == "old.user"


def test_trainees_cannot_read_the_audit_trail_through_the_api(client):
    from tests.conftest import headers
    h = headers("trainee.demo")
    for path in ("/api/audit", "/api/audit/verify", "/api/ai-runs/1"):
        assert client.get(path, headers=h).status_code == 403
    for role in ("processor.demo", "underwriter.demo"):  # ordinary staff cannot read colleagues' activity
        assert client.get("/api/audit", headers=headers(role)).status_code == 403
    assert client.get("/api/audit", headers=headers("supervisor.demo")).status_code == 200

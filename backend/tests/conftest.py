"""Tests run against a throw-away database and never call external APIs.

Set TEST_POSTGRES=1 (with requirements-dev.txt installed) to run the whole suite on a real embedded PostgreSQL.
"""
import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="ussa-test-")
_database_url = ""
if os.environ.get("TEST_POSTGRES") == "1":
    import pgserver

    _pg = pgserver.get_server(tempfile.mkdtemp(prefix="ussa-pg-"), cleanup_mode="delete")
    _database_url = _pg.get_uri().replace("postgresql://", "postgresql+psycopg://")
os.environ.update({"DATA_DIR": _tmp, "SYNTHETIC_DIR": os.path.join(_tmp, "synthetic"),
                   "DATABASE_URL": _database_url, "AI_PROVIDER": "mock", "API_RATE_LIMIT_PER_MINUTE": "100000",
                   "JOB_WORKER": "false", "MALWARE_SCAN": "off", "VECTOR_SEARCH": "off",
                   "DEMO_QUICK_LOGIN": "true", "LOG_DIR": os.path.join(_tmp, "logs"), "DEMO_PASSWORD": "Synthetic-Demo-2026"})
for i in range(1, 6):
    os.environ[f"GEMINI_API_KEY_{i}"] = ""

import pytest
from fastapi.testclient import TestClient

from app.services.rules.registry import load_registry
from app.services.synthetic.generator import generate_applications

CSRF = {"X-Requested-With": "copilot"}
_client: TestClient | None = None


@pytest.fixture(scope="session")
def registry():
    return load_registry()


@pytest.fixture(scope="session")
def synthetic_apps():
    return generate_applications(20261127)


@pytest.fixture(scope="session")
def client():
    global _client
    from app.main import app
    with TestClient(app) as c:
        _client = c
        yield c


def headers(user: str = "processor.demo") -> dict:
    """Sign in as a demo account and return request headers (bearer token + CSRF header)."""
    r = _client.post("/api/auth/quick-login", json={"username": user}, headers=CSRF)
    assert r.status_code == 200, r.text
    _client.cookies.clear()  # identity comes only from the header, never a left-over cookie
    return {**CSRF, "Authorization": f"Bearer {r.json()['token']}"}

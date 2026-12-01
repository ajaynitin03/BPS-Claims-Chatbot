"""FastAPI entry point."""
from __future__ import annotations

import logging
import re
import threading
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import applications, auth, chat, claims, guide, platform, simulator
from app.core.config import get_settings
from app.db.session import SessionLocal, create_all
from app.models import User
from app.services import jobs
from app.services.audit import correlation_id
from app.services.governance import get_governance
from app.services.knowledge import vectors
from app.services.knowledge.ingest import sync_knowledge
from app.services.retention import purge
from app.services.rules.registry import get_registry
from app.services.simulator import config as sim_config
from app.services.synthetic.seed import reset_demo_data

log = logging.getLogger("copilot")
CSRF_HEADER = "x-requested-with"
# style-src needs 'unsafe-inline' for React style attributes; scripts are same-origin only
UI_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
          "font-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'")


def _setup_logging() -> None:
    log_dir = get_settings().log_dir
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(log_dir / "backend.log", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    if not any(isinstance(h, logging.FileHandler) for h in log.handlers):
        log.addHandler(handler)
    log.setLevel(logging.INFO)


def _index_for_meaning_search() -> None:
    try:
        with SessionLocal() as db:
            if vectors.ensure_index(db, get_settings().index_path):
                log.info("search by meaning is ready")
    except Exception:  # optional: keyword search keeps working
        log.exception("could not prepare search by meaning")


@asynccontextmanager
async def lifespan(_: FastAPI):
    _setup_logging()
    settings = get_settings()
    if settings.allow_real_data or not settings.demo_only:
        raise RuntimeError("This prototype only supports DEMO_ONLY=true and ALLOW_REAL_DATA=false.")
    get_registry()  # invalid configuration stops startup
    get_governance()
    sim_config.check()  # the simulator answer key must agree with the KC
    create_all()
    with SessionLocal() as db:
        empty = db.query(User).count() == 0
    if empty:
        log.info("Empty database: seeding synthetic demonstration data")
        reset_demo_data()
    with SessionLocal() as db:
        if sync_knowledge(db, settings.knowledge_dir, settings.index_path):
            log.info("knowledge files changed: reloaded")
        purge(db)
    if settings.job_worker:
        jobs.start_worker()
        threading.Thread(target=_index_for_meaning_search, daemon=True).start()  # takes about a minute, once
    yield
    jobs.stop_worker()


app = FastAPI(title="Underwriting Assistant (SYNTHETIC DEMO)", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins.split(","), allow_credentials=True,
                   allow_methods=["GET", "POST", "PATCH", "DELETE"],
                   allow_headers=["Content-Type", "Authorization", "X-Requested-With", "X-Request-ID"],
                   expose_headers=["X-Request-ID"])
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])


@app.middleware("http")
async def request_context(request: Request, call_next):
    supplied = request.headers.get("x-request-id", "")
    rid = supplied if re.fullmatch(r"[A-Za-z0-9-]{8,64}", supplied) else uuid.uuid4().hex
    token = correlation_id.set(rid)
    try:
        # A custom header forces a CORS preflight, so other web origins cannot trigger state changes (CSRF).
        if request.method in ("POST", "PATCH", "PUT", "DELETE") and not request.headers.get(CSRF_HEADER):
            response = JSONResponse({"detail": "X-Requested-With header is required."}, status_code=400)
        else:
            try:
                response = await call_next(request)
            except Exception:
                log.exception("unhandled error rid=%s path=%s", rid, request.url.path)
                response = JSONResponse({"detail": "Internal error", "request_id": rid}, status_code=500)
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api"):
            response.headers.setdefault("Cache-Control", "no-store")
        elif not request.url.path.startswith("/docs"):
            response.headers.setdefault("Content-Security-Policy", UI_CSP)
            response.headers["Cache-Control"] = ("public, max-age=31536000, immutable"
                                                 if request.url.path.startswith("/assets/") and response.status_code == 200
                                                 else "no-store")
        log.info("rid=%s %s %s -> %s", rid, request.method, request.url.path, response.status_code)
        return response
    finally:
        correlation_id.reset(token)


for r in (auth.router, platform.public, platform.router, applications.router, claims.router, chat.router, guide.router,
          simulator.router, simulator.kc_router):
    app.include_router(r)


def _mount_frontend(dist) -> None:  # noqa: ANN001
    """Serve the built single-page app, so a presentation needs only this one process (no Node dev server)."""
    index = dist / "index.html"
    if not index.exists():
        return
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        return FileResponse(index)  # client-side routes all load the same page


_mount_frontend(get_settings().frontend_dist)

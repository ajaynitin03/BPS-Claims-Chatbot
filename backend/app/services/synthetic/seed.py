"""Synthetic Demo Data Reset: rebuild database, documents and knowledge index to a known starting state."""
from __future__ import annotations

import json
from datetime import date, timedelta

from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal, create_all, drop_all, get_engine
from app.models import Applicant, Application, Claim, EvidenceRequest, Job, User, WorkflowRun, utcnow
from app.services import governance, jobs
from app.services.audit import archive, audit
from app.services.auth import hash_password
from app.services.claims.service import analyse
from app.services.documents.intake import store_document
from app.services.documents.parser import parse_document
from app.services.knowledge.ingest import ingest
from app.services.rules.registry import Registry, reload_registry
from app.services.synthetic.generator import (
    SynthDocument, demo_upload_samples, generate_applications, generate_claims,
)
from app.services.underwriting.service import execute

# username, display name, role, underwriting authority level
USERS = [("trainee.demo", "Tara Trainee", "trainee", 0), ("processor.demo", "Priya Processor", "processor", 0), ("underwriter.demo", "Uma Underwriter", "underwriter", 1),
         ("senior.demo", "Sam Senior Underwriter", "underwriter", 2),
         ("supervisor.demo", "Sasha Supervisor", "supervisor", 3), ("admin.demo", "Alex Admin", "admin", 0)]


def _add_docs(db: Session, docs: list[SynthDocument], **owner) -> None:  # noqa: ANN003
    for d in docs:
        data = d.text.encode("utf-8")
        parsed = parse_document(d.filename, data, get_settings().max_upload_bytes)
        store_document(db, parsed=parsed, data=data, filename=d.filename, doc_type=d.doc_type,
                       uploaded_by="synthetic-generator", **owner)


def _write_samples(seed: int, apps, claims) -> None:  # noqa: ANN001
    root = get_settings().synthetic_dir
    expected = root / "expected_results"
    expected.mkdir(parents=True, exist_ok=True)
    (expected / "expected_underwriting.json").write_text(json.dumps(
        {"designation": "SYNTHETIC DEMONSTRATION DATA", "seed": seed,
         "cases": {a.application_number: {"product_line": a.product_line, "archetype": a.archetype,
                                          "expected_final_status": a.expected_final_status} for a in apps}},
        indent=1), encoding="utf-8")
    (expected / "expected_claims.json").write_text(json.dumps(
        {"designation": "SYNTHETIC DEMONSTRATION DATA", "seed": seed,
         "claims": {c.claim_number: {"claim_type": c.claim_type,
                                     "expected_missing_documents": c.expected_missing_documents} for c in claims}},
        indent=1), encoding="utf-8")
    for rel, text in demo_upload_samples(seed).items():
        p = root / "documents" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        if rel.endswith("lease_agreement.txt"):
            _render_scan(text, p.with_name("lease_agreement_scan.png"))


def _render_scan(text: str, path) -> None:  # noqa: ANN001
    """A picture of the same document, for demonstrating on-device OCR."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        lines = [ln.lstrip("> ") for ln in text.splitlines() if ln.strip()]
        big, small = ImageFont.truetype("arial.ttf", 34), ImageFont.truetype("arial.ttf", 22)
        img = Image.new("RGB", (1240, 200 + 66 * len(lines)), (248, 246, 240))
        draw = ImageDraw.Draw(img)
        draw.text((70, 50), lines[0], fill=(150, 40, 30), font=small)
        for i, line in enumerate(lines[1:]):
            draw.text((70, 130 + i * 66), line, fill=(25, 25, 35), font=big)
        img.rotate(0.6, expand=False, fillcolor=(248, 246, 240), resample=Image.BICUBIC).save(path)
    except OSError:
        pass  # no suitable font: the text sample is still available


def _seed_workflow_states(db: Session) -> None:
    """Give the follow-up and approval queues realistic starting content."""
    waiting = db.scalars(select(Application).where(Application.status == "AWAITING_EVIDENCE",
                                                   ~Application.application_number.like("APP-DEMO%"))
                         .order_by(Application.id).limit(8)).all()
    for app, days in zip(waiting, (2, 4, 8, 11, 13, 16, 19, 1)):
        asked = utcnow() - timedelta(days=days)
        req: EvidenceRequest = governance.open_evidence_request(
            db, app, ["Outstanding items listed on the file"], "processor.demo", requested_on=asked.date())
        req.requested_at = asked
        app.status = "INFORMATION_REQUESTED"
    declined = db.scalar(select(Application).where(Application.status == "HUMAN_DECLINE_REVIEW").limit(1))
    if declined:
        run = db.scalar(select(WorkflowRun).where(WorkflowRun.application_id == declined.id)
                        .order_by(WorkflowRun.id.desc()).limit(1))
        proposer = db.scalar(select(User).where(User.username == "underwriter.demo"))
        governance.decide(db, declined, run, proposer, "decline_simulated", "R05",
                          "Synthetic product eligibility not met; proposing decline for second review.")
        audit(db, actor=proposer.username, role=proposer.role, action="REVIEW_DECLINE_SIMULATED",
              entity_type="application", entity_ref=declined.application_number,
              previous={"status": "HUMAN_DECLINE_REVIEW"}, new={"status": declined.status})
    db.commit()


def reset_demo_data(actor: str = "system", role: str = "admin") -> dict:
    with jobs.pause():  # never reset underneath a running background job
        return _reset(actor, role)


def _reset(actor: str, role: str) -> dict:
    settings = get_settings()
    registry: Registry = reload_registry()  # fail before destroying anything if configuration is invalid
    seed = settings.synthetic_seed
    apps, claims = generate_applications(seed), generate_claims(seed)

    if inspect(get_engine()).has_table("audit_logs"):
        columns = {c["name"] for c in inspect(get_engine()).get_columns("audit_logs")}
        if "entry_hash" in columns:
            with SessionLocal() as old:
                archive(old, settings.audit_archive_dir)  # history survives the reset
    drop_all()
    create_all()
    for pattern in ("DOC-*", "CHAT-*"):  # only files this application created
        for f in settings.storage_dir.glob(pattern):
            f.unlink(missing_ok=True)
    db = SessionLocal()
    try:
        password = hash_password(settings.demo_password)
        for username, display, user_role, level in USERS:
            db.add(User(username=username, display_name=display, role=user_role, authority_level=level,
                        password_hash=password))
        now = utcnow()
        created: list[tuple[Application, int]] = []
        applicants: dict[str, Applicant] = {}
        for i, a in enumerate(apps):
            p = a.applicant
            applicant = applicants.get(p["applicant_ref"])
            if applicant is None:
                applicant = Applicant(**{**p, "date_of_birth": date.fromisoformat(p["date_of_birth"])})
                applicants[p["applicant_ref"]] = applicant
                db.add(applicant)
                db.flush()
            row = Application(
                application_number=a.application_number, applicant=applicant, product_line=a.product_line,
                priority=a.priority, channel=a.channel, data=a.data, archetype=a.archetype,
                received_at=now - timedelta(days=a.days_ago, minutes=i), updated_at=now - timedelta(days=a.days_ago))
            db.add(row)
            db.flush()
            _add_docs(db, a.documents, application=row)
            created.append((row, i))
        db.commit()

        # Pre-evaluate most files so dashboards have history; keep demo cases and ~30% unprocessed.
        processed = 0
        for row, i in created:
            if not row.application_number.startswith("APP-DEMO") and i % 10 not in (3, 6, 9):
                db.refresh(row)
                execute(db, row, registry, "batch.seed", "system")
                processed += 1
                db.commit()

        for c in claims:
            claim = Claim(
                claim_number=c.claim_number, policy_number=c.policy_number, product_line=c.product_line,
                claim_type=c.claim_type, claimant_name=c.claimant_name, loss_date=date.fromisoformat(c.loss_date),
                data=c.data, reported_at=now - timedelta(days=c.days_ago))
            db.add(claim)
            db.flush()
            _add_docs(db, c.documents, claim=claim)
            db.flush()
            if not c.claim_number.startswith("CLM-DEMO"):
                claim.status = analyse(db, claim, registry)["suggested_triage_status"]
        db.commit()

        _seed_workflow_states(db)

        kb = ingest(db, settings.knowledge_dir, settings.index_path)
        summary = {"applications": len(apps), "pre_evaluated": processed, "claims": len(claims),
                   "knowledge_documents": kb["documents"], "knowledge_chunks": kb["chunks"],
                   "knowledge_errors": kb["errors"], "seed": seed}
        db.add(Job(job_type="demo_reset", status="succeeded", requested_by=actor, result=summary,
                   finished_at=utcnow()))
        audit(db, actor=actor, role=role, action="DEMO_DATA_RESET", entity_type="system", entity_ref="demo",
              new=summary)
        db.commit()
        _write_samples(seed, apps, claims)
        return summary
    finally:
        db.close()

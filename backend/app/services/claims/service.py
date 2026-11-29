"""Claims intelligence: documentation triage only. Never determines coverage, liability or payment."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Claim, Document
from app.services.ai.safety import contains_injection
from app.services.documents.intake import effective_fields
from app.services.rules.conditions import _MISSING, evaluate, resolve
from app.services.rules.facts import READABILITY_THRESHOLD, norm_date, values_match
from app.services.rules.registry import Registry

DISCLAIMER = ("Triage and documentation check only. Coverage, liability and payment are decided by a human "
              "adjuster or claims examiner.")
# (claim fact, document type, document field, comparison)
CONSISTENCY_CHECKS = [
    ("loss_date", "fnol_report", "loss_date", "date"),
    ("loss_date", "police_report", "incident_date", "date"),
    ("date_of_death", "death_certificate", "date_of_death", "date"),
    ("insured_name", "death_certificate", "insured_name", "name"),
    ("police_report_number", "police_report", "report_number", "normalized"),
]


class UnknownClaimType(ValueError):
    pass


def claim_config(registry: Registry, claim_type: str):  # noqa: ANN201
    for c in registry.claims.claim_types:
        if c.claim_type == claim_type:
            return c
    raise UnknownClaimType(f"Unknown claim type '{claim_type}'")


def claim_documents(db: Session, claim: Claim) -> list[Document]:
    return list(db.scalars(select(Document).options(selectinload(Document.extractions))
                           .where(Document.claim_id == claim.id).order_by(Document.id)
                           .execution_options(populate_existing=True)).all())


def analyse(db: Session, claim: Claim, registry: Registry) -> dict:
    cfg = claim_config(registry, claim.claim_type)
    docs = claim_documents(db, claim)
    facts = {"data": claim.data}
    required = list(cfg.required_documents)
    required += [c.doc_type for c in cfg.conditional_documents if evaluate(c.when, facts) and c.doc_type not in required]
    present = {d.doc_type for d in docs}
    illegible = [d.doc_type for d in docs if d.readability_score < READABILITY_THRESHOLD]
    missing_fields = []
    for path in cfg.required_fields:
        v = resolve(facts, path)
        if v is _MISSING or v in (None, ""):
            missing_fields.append(path.removeprefix("data."))

    extracted, inconsistencies, warnings = [], [], []
    for d in docs:
        fields, conf = effective_fields(d)
        extracted.append({"document_ref": d.document_ref, "doc_type": d.doc_type, "fields": fields,
                          "min_confidence": conf, "readability": d.readability_score})
        if contains_injection(d.text_content):
            warnings.append(f"{d.document_ref} ({d.doc_type}) contains text that looks like instructions to an AI. "
                            "It is treated as data only. Please review the document.")
        if d.readability_score >= READABILITY_THRESHOLD:
            for key, doc_type, field_name, mode in CONSISTENCY_CHECKS:
                a, b = claim.data.get(key), fields.get(field_name)
                if d.doc_type == doc_type and a and b and not values_match(a, b, mode):
                    inconsistencies.append(f"{key}: claim record '{a}' vs {doc_type} '{b}'")

    possible_duplicates = [
        o.claim_number for o in db.scalars(select(Claim).where(
            Claim.id != claim.id, Claim.claim_type == claim.claim_type)).all()
        if o.policy_number == claim.policy_number and norm_date(o.loss_date) == norm_date(claim.loss_date)]

    missing_docs = [r for r in required if r not in present]
    if missing_docs or illegible or missing_fields:
        triage = "AWAITING_DOCUMENTS"
    elif inconsistencies or possible_duplicates or warnings:
        triage = "NEEDS_REVIEW"
    else:
        triage = "READY_FOR_ADJUSTER"
    return {"claim_number": claim.claim_number, "claim_type": cfg.claim_type, "claim_type_name": cfg.display_name,
            "required_documents": required, "present_documents": sorted(present), "missing_documents": missing_docs,
            "illegible_documents": illegible, "missing_fields": missing_fields, "extracted": extracted,
            "inconsistencies": inconsistencies, "possible_duplicates": possible_duplicates,
            "security_warnings": warnings, "suggested_triage_status": triage,
            "guidance_doc_ids": cfg.guidance_doc_ids, "disclaimer": DISCLAIMER}

"""Deterministic fact derivation: turns an application + its documents into the facts dict the engine evaluates.

All integrity checks (completeness, identity, contradictions, duplicates) are computed HERE, before the workflow,
so the fast-track gate (S01) consumes them and early termination never bypasses data validation.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from difflib import SequenceMatcher
from typing import Any

from app.services.rules.conditions import _MISSING, evaluate, resolve
from app.services.rules.config_schema import FieldComparison, ProductConfig

READABILITY_THRESHOLD = 0.85
POTENTIAL_DUPLICATE_NAME_SIMILARITY = 0.85

_ADDR_ABBREV = {"street": "st", "avenue": "ave", "road": "rd", "drive": "dr", "lane": "ln", "boulevard": "blvd",
                "court": "ct", "place": "pl", "apartment": "apt", "suite": "ste", "north": "n", "south": "s",
                "east": "e", "west": "w"}


@dataclass
class DocumentFacts:
    ref: str
    doc_type: str
    readability: float
    fields: dict[str, Any]
    min_confidence: float | None


@dataclass
class OtherApplication:
    application_number: str
    product_line: str
    full_name: str
    date_of_birth: str | None
    address_line: str | None
    asset_key: str | None


@dataclass
class FactInputs:
    application_number: str
    product_line: str
    version: int
    channel: str
    applicant: dict
    data: dict
    documents: list[DocumentFacts]
    others: list[OtherApplication] = field(default_factory=list)
    as_of: str | None = None  # reference date for expiry checks; stored in the facts snapshot for replay


# ---------- normalisation ----------
def norm_text(v: Any) -> str:
    s = re.sub(r"[^\w\s]", " ", str(v).lower())
    return " ".join(_ADDR_ABBREV.get(t, t) for t in s.split())


def norm_name(v: Any) -> str:
    return " ".join(re.sub(r"[^a-z\s]", " ", str(v).lower()).split())


def norm_date(v: Any) -> str | None:
    if isinstance(v, (date, datetime)):
        return v.strftime("%Y-%m-%d")
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d %B %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def norm_number(v: Any) -> float | None:
    try:
        return float(re.sub(r"[,$\s]", "", str(v)))
    except ValueError:
        return None


def values_match(a: Any, b: Any, mode: str) -> bool:
    if mode == "exact":
        return str(a).strip() == str(b).strip()
    if mode == "name":
        return norm_name(a) == norm_name(b)
    if mode == "date":
        return norm_date(a) is not None and norm_date(a) == norm_date(b)
    if mode == "number":
        na, nb = norm_number(a), norm_number(b)
        return na is not None and na == nb
    return norm_text(a) == norm_text(b)


def _blank(v: Any) -> bool:
    return v is _MISSING or v is None or v == "" or (isinstance(v, (list, dict)) and not v)


# ---------- derivation ----------
def build_base_facts(inp: FactInputs) -> dict:
    a = inp.applicant
    applicant = {
        "first_name": a.get("first_name"), "last_name": a.get("last_name"),
        "full_name": " ".join(x for x in (a.get("first_name"), a.get("last_name")) if x) or None,
        "date_of_birth": a.get("date_of_birth"), "email": a.get("email"), "phone": a.get("phone"),
        "address": {"line": a.get("address_line"), "city": a.get("city"), "state": a.get("state"),
                    "postal_code": a.get("postal_code")},
    }
    by_type: dict[str, dict] = {}
    for d in inp.documents:
        # if several docs of one type exist, keep the most readable one as primary evidence
        if d.doc_type not in by_type or d.readability > by_type[d.doc_type]["readability"]:
            by_type[d.doc_type] = {"ref": d.ref, "readability": round(d.readability, 3), "fields": d.fields,
                                   "min_confidence": d.min_confidence}
    facts = {
        "application": {"number": inp.application_number, "product_line": inp.product_line,
                        "version": inp.version, "channel": inp.channel,
                        "as_of": inp.as_of or date.today().isoformat()},
        "applicant": applicant,
        "documents": {"present": sorted(by_type), "by_type": by_type},
    }
    for section in ("territory", "exposure", "coverage", "prior_insurance", "loss_history", "risk", "declarations"):
        facts[section] = dict(inp.data.get(section) or {})
    if inp.product_line == "life":
        bens = facts["coverage"].get("beneficiaries") or []
        facts["coverage"]["beneficiary_count"] = len(bens)
        facts["coverage"]["beneficiary_share_total"] = sum(float(b.get("share_percent") or 0) for b in bens)
        facts["coverage"]["beneficiaries_missing_relationship"] = [
            b.get("name") or "unnamed" for b in bens if not b.get("relationship")]
    if inp.product_line == "auto":
        vin = facts["exposure"].get("vin")
        facts["exposure"]["vin_valid"] = bool(vin) and bool(re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", str(vin)))
    return facts


def _compare(checks: list[FieldComparison], facts: dict) -> list[str]:
    out = []
    by_type = facts["documents"]["by_type"]
    for c in checks:
        app_v = resolve(facts, c.app_fact)
        doc = by_type.get(c.doc_type)
        # an illegible document is an evidence gap (S12), never the basis for a contradiction finding
        readable = doc is not None and doc["readability"] >= READABILITY_THRESHOLD
        doc_v = doc["fields"].get(c.doc_field) if readable else None
        if _blank(app_v) or _blank(doc_v):
            continue  # absence is an evidence gap (handled elsewhere), never a contradiction
        if not values_match(app_v, doc_v, c.compare):
            out.append(f"{c.label}: application '{app_v}' vs {c.doc_type} '{doc_v}' [{c.id}]")
    return out


def _named(checks, facts: dict) -> list[str]:  # noqa: ANN001
    return [f"{c.description} [{c.id}]" for c in checks if evaluate(c.violation, facts)]


def _duplicates(inp: FactInputs, facts: dict, product: ProductConfig) -> tuple[list[str], list[str]]:
    name = norm_name(facts["applicant"]["full_name"] or "")
    dob = norm_date(facts["applicant"]["date_of_birth"]) if facts["applicant"]["date_of_birth"] else None
    addr = norm_text(facts["applicant"]["address"]["line"] or "")
    asset = resolve(facts, product.duplicate_asset_fact) if product.duplicate_asset_fact else None
    asset_n = norm_text(asset) if not _blank(asset) else None
    exact, potential = [], []
    for o in inp.others:
        if o.product_line != inp.product_line or o.application_number == inp.application_number:
            continue
        o_name, o_dob = norm_name(o.full_name), (norm_date(o.date_of_birth) if o.date_of_birth else None)
        o_asset = norm_text(o.asset_key) if o.asset_key else None
        same_person = name and o_name == name and dob and o_dob == dob
        same_asset = asset_n is not None and o_asset == asset_n
        if same_person and (same_asset or product.duplicate_asset_fact is None):
            exact.append(f"{o.application_number} (same applicant, date of birth and insured asset)")
            continue
        sim = SequenceMatcher(None, name, o_name).ratio() if name and o_name else 0.0
        if same_asset:
            potential.append(f"{o.application_number} (same insured asset, applicant '{o.full_name}')")
        elif sim >= POTENTIAL_DUPLICATE_NAME_SIMILARITY and (
                (dob and o_dob == dob) or (addr and o.address_line and norm_text(o.address_line) == addr)):
            potential.append(f"{o.application_number} (similar name '{o.full_name}', {sim:.0%} match, "
                             f"shared date of birth or address)")
    return exact, potential


def derive_facts(inp: FactInputs, product: ProductConfig) -> dict:
    facts = build_base_facts(inp)

    def missing(paths: list[str]) -> list[str]:
        return [p for p in paths if _blank(resolve(facts, p))]

    required_docs = list(product.required_documents)
    for cd in product.conditional_documents:
        if evaluate(cd.when, facts) and cd.doc_type not in required_docs:
            required_docs.append(cd.doc_type)
    by_type = facts["documents"]["by_type"]
    present = facts["documents"]["present"]
    min_confs = [d["min_confidence"] for d in by_type.values() if d["min_confidence"] is not None]

    derived: dict[str, Any] = {
        "missing_required_fields": missing(product.required_fields),
        "missing_territory_fields": missing(product.territory_fields),
        "missing_exposure_fields": missing(product.exposure_fields),
        "missing_prior_insurance_fields": missing(product.prior_insurance_fields),
        "missing_loss_disclosure_fields": missing(product.loss_disclosure_fields),
        "missing_risk_fields": missing(product.risk_fields),
        "required_documents": required_docs,
        "missing_documents": [d for d in required_docs if d not in present],
        "illegible_documents": [f"{t} (readability {by_type[t]['readability']:.0%})" for t in required_docs
                                if t in by_type and by_type[t]["readability"] < READABILITY_THRESHOLD],
        "identity_document_present": any(t in present for t in product.identity_documents),
        "missing_identity_documents": [] if any(t in present for t in product.identity_documents)
        else [product.identity_documents[0]],
        "ownership_document_present": any(t in present for t in product.ownership_documents),
        "missing_ownership_documents": [] if any(t in present for t in product.ownership_documents)
        else [product.ownership_documents[0]],
        "territory_supported": (facts["territory"].get("state") in product.supported_states)
        if facts["territory"].get("state") else None,
        "min_extraction_confidence": round(min(min_confs), 3) if min_confs else None,
    }
    as_of = facts["application"]["as_of"]
    derived["expired_documents"] = [
        f"{t} (expired {exp})" for t, d in sorted(by_type.items())
        if (exp := norm_date(d["fields"].get("expiry_date") or "")) and exp < as_of]
    derived["unsigned_documents"] = [
        t for t, d in sorted(by_type.items())
        if str(d["fields"].get("signed", "")).strip().lower() in ("no", "false", "unsigned")]
    facts["derived"] = derived
    derived["identity_mismatches"] = _compare(product.identity_checks, facts)
    derived["ownership_mismatches"] = _compare(product.ownership_checks, facts)
    derived["contradictions"] = _compare(product.cross_checks, facts)
    derived["eligibility_violations"] = _named(product.eligibility_checks, facts)
    derived["exposure_issues"] = _named(product.exposure_checks, facts)
    derived["coverage_violations"] = _named(product.coverage_checks, facts)
    derived["referral_triggers"] = _named(product.referral_triggers, facts)
    derived["exact_duplicates"], derived["potential_duplicates"] = _duplicates(inp, facts, product)
    derived["all_duplicates"] = derived["exact_duplicates"] + derived["potential_duplicates"]
    derived["missing_evidence_summary"] = (
        [f"field: {f}" for f in derived["missing_required_fields"]] +
        [f"document: {d}" for d in derived["missing_documents"]])
    return facts

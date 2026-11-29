"""Task-specific AI operations, each with a Pydantic output schema and a deterministic local fallback."""
from __future__ import annotations

import re

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Application, Claim, WorkflowRun
from app.services.ai import safety
from app.services.ai.service import AIResult, AIService
from app.services.claims.service import DISCLAIMER, analyse
from app.services.documents.intake import effective_fields
from app.services.knowledge.retriever import FTSRetriever, RetrievedChunk, query_terms
from app.services.rules.registry import Registry
from app.services.underwriting.service import current_facts

PROMPT_VERSION = "2026-11-27.1"
INSUFFICIENT = ("The knowledge base does not contain enough information to answer this question. "
                "Please check with a human subject-matter expert.")


class AnswerOut(BaseModel):
    answer: str
    citations: list[str]
    inferences: list[str]
    insufficient: bool


class SummaryOut(BaseModel):
    headline: str
    key_facts: list[str]
    attention_items: list[str]
    suggested_next_steps: list[str]


class FieldOut(BaseModel):
    name: str
    value: str
    evidence_quote: str


class ExtractionOut(BaseModel):
    document_type: str
    fields: list[FieldOut]


def _retriever() -> FTSRetriever:
    return FTSRetriever(get_settings().index_path)


def _source_from_chunk(c: RetrievedChunk) -> dict:
    return {"id": c.chunk_id, "kind": "knowledge", "title": c.title, "section": c.heading, "version": c.version,
            "effective_date": c.effective_date, "source_type": c.source_type, "doc_id": c.doc_id,
            "product_line": c.product_line, "synthetic": c.is_synthetic, "page": c.page, "text": c.text}


def _case_source(sid: str, title: str, section: str, text: str) -> dict:
    return {"id": sid, "kind": "case_evidence", "title": title, "section": section, "version": None,
            "source_type": "synthetic", "synthetic": True, "text": text}


def latest_run(db: Session, application_id: int) -> WorkflowRun | None:
    return db.scalar(select(WorkflowRun).where(WorkflowRun.application_id == application_id)
                     .order_by(WorkflowRun.id.desc()).limit(1))


def application_case_sources(db: Session, app: Application, registry: Registry) -> list[dict]:
    """Case evidence as citable sources, computed deterministically from the record."""
    n = app.application_number
    facts = current_facts(db, app, registry)
    d = facts["derived"]
    title = f"Application {n}"
    sources = [_case_source(f"CASE:{n}:overview", title, "Overview", "\n".join([
        f"Applicant: {app.applicant.full_name}", f"Product: {app.product_line}", f"Status: {app.status}",
        f"Coverage: {app.data.get('coverage')}", f"Exposure: {app.data.get('exposure')}"]))]
    sources.append(_case_source(f"CASE:{n}:gaps", title, "Missing evidence and issues", "\n".join([
        f"Missing fields: {', '.join(d['missing_required_fields']) or 'none'}",
        f"Missing documents: {', '.join(d['missing_documents']) or 'none'}",
        f"Illegible documents: {', '.join(d['illegible_documents']) or 'none'}",
        f"Contradictions: {'; '.join(d['contradictions'] + d['identity_mismatches'] + d['ownership_mismatches']) or 'none'}",
        f"Duplicates: {'; '.join(d['all_duplicates']) or 'none'}",
        f"Coverage issues: {'; '.join(d['coverage_violations']) or 'none'}"])))
    for doc in sorted(app.documents, key=lambda x: x.id):
        fields, _ = effective_fields(doc)
        sources.append(_case_source(f"CASE:{n}:{doc.document_ref}", title, f"Document: {doc.doc_type}",
                                    "\n".join(f"{k}: {v}" for k, v in fields.items()) or "(no fields extracted)"))
    run = latest_run(db, app.id)
    if run:
        for e in run.executions:
            sources.append(_case_source(
                f"CASE:{n}:{e.scenario_id}", title, f"Scenario {e.sequence}: {e.scenario_name}",
                f"Outcome: {e.outcome}\nRule: {e.rule_id or '-'} v{e.rule_version or '-'}\nReason: {e.reason}"))
    return sources


def claim_case_sources(db: Session, claim: Claim, registry: Registry) -> list[dict]:
    a = analyse(db, claim, registry)
    n = claim.claim_number
    title = f"Claim {n}"
    sources = [_case_source(f"CASE:{n}:overview", title, "Claim record", "\n".join(
        [f"Claim type: {a['claim_type_name']}", f"Claimant: {claim.claimant_name}", f"Loss date: {claim.loss_date}"]
        + [f"{k}: {v}" for k, v in claim.data.items()])),
        _case_source(f"CASE:{n}:gaps", title, "Missing documents and checks", "\n".join([
            f"Missing documents: {', '.join(a['missing_documents']) or 'none'}",
            f"Missing fields: {', '.join(a['missing_fields']) or 'none'}",
            f"Inconsistencies: {'; '.join(a['inconsistencies']) or 'none'}"]))]
    for d in a["extracted"]:
        sources.append(_case_source(f"CASE:{n}:{d['document_ref']}", title, f"Document: {d['doc_type']}",
                                    "\n".join(f"{k}: {v}" for k, v in d["fields"].items())))
    return sources


_CASE_WORDS = re.compile(r"(?i)\b(this|the) (application|applicant|case|file|claim)\b|\bmissing\b|\bscenario\s*\d+\b|"
                         r"\bsummari[sz]e\b|\bevidence\b|\breferred\b|\bsubmitted\b|\bduplicate\b|\bcontradict")


def _select_case_sources(question: str, sources: list[dict]) -> list[dict]:
    """Pick the case evidence relevant to the question (keeps prompts small)."""
    q = question.lower()
    m = re.search(r"scenario\s*0?(\d{1,2})", q)
    if m:
        sid = f"S{int(m.group(1)):02d}"
        return [s for s in sources if s["id"].endswith(f":{sid}")]
    if "missing" in q or "outstanding" in q:
        return [s for s in sources if s["id"].endswith(":gaps")]
    if "contradict" in q or "inconsisten" in q or "duplicate" in q:
        return [s for s in sources if s["id"].endswith(":gaps")]
    if "referred" in q or "why" in q or "status" in q:
        hits = [s for s in sources if re.search(r"Outcome: (REFER|FAIL|PENDING_EVIDENCE)", s["text"])
                and not s["id"].endswith(":S01")]
        return hits or [s for s in sources if s["id"].endswith((":overview", ":gaps"))]
    if "document" in q or "evidence" in q or "summar" in q:
        return [s for s in sources if "Document:" in s["section"] or s["id"].endswith((":overview", ":gaps"))]
    return [s for s in sources if _CASE_WORDS.search(q) and s["id"].endswith((":overview", ":gaps"))]


def _readable(line: str) -> str:
    """Turn stored field names such as `loss_date:` or `Document: fnol_report` into plain words."""
    line = re.sub(r"\b[a-z]+(?:_[a-z0-9]+)+(?=:)", lambda m: m.group(0).replace("_", " "), line)
    return re.sub(r"(?<=Document: )[a-z]+(?:_[a-z]+)+", lambda m: m.group(0).replace("_", " "), line)


def _extractive_answer(question: str, case: list[dict], knowledge: list[dict]) -> dict:
    """Local mode: quote the best-matching evidence verbatim. No generation, so nothing can be invented."""
    if not case and not knowledge:
        return {"answer": INSUFFICIENT, "citations": [], "inferences": [], "insufficient": True}
    terms = query_terms(question)
    lines, cites = [], []
    if case:
        lines.append("**From the case record:**")
        for s in case[:8]:
            body = "; ".join(_readable(x) for x in s["text"].splitlines() if x and not x.endswith(": none"))
            lines.append(f"- {_readable(s['section'])}: {body[:420] or 'no open items'} [{s['id']}]")
            cites.append(s["id"])
    for s in knowledge[: (1 if case else 3)]:
        clean, _ = safety.neutralise(s["text"])
        sentences = [x.strip(" -|") for x in re.split(r"(?<=[.!?])\s+|\n+", clean)
                     if len(x.strip()) > 25 and not x.startswith(("|", "#", ">"))]
        ranked = sorted(sentences, key=lambda x: -sum(1 for t in terms if t[:5] in x.lower()))[:3]
        if not ranked:
            ranked = [clean[:300]]
        ordered = [x for x in sentences if x in ranked] or ranked
        lines.append(f"**{s['title']} — {s['section']}** (v{s['version']}): {' '.join(ordered)} [{s['id']}]")
        cites.append(s["id"])
    return {"answer": "\n".join(lines), "citations": cites, "inferences": [], "insufficient": False}


def answer_question(db: Session, ai: AIService, registry: Registry, question: str, *, product_line: str | None = None,
                    application: Application | None = None, claim: Claim | None = None,
                    requested_by: str = "system") -> dict:
    settings = get_settings()
    case_sources: list[dict] = []
    doc_types = None
    case_ref = case_version = None
    if application is not None:
        product_line = product_line or application.product_line
        case_sources = _select_case_sources(question, application_case_sources(db, application, registry))
        case_ref, case_version = application.application_number, application.version
    elif claim is not None:
        product_line = product_line or claim.product_line
        case_sources = _select_case_sources(question, claim_case_sources(db, claim, registry))
        doc_types = ["claims_guide", "document_requirements", "faq", "glossary", "product_guide"]
        case_ref, case_version = claim.claim_number, claim.version

    chunks = _retriever().search(db, question, product_line=product_line, doc_types=doc_types,
                                 top_k=settings.retrieval_top_k, gate="broad" if ai.provider is not None else "strict")
    knowledge, used = [], 0
    for c in chunks:
        if used + len(c.text) > settings.retrieval_max_context_chars and knowledge:
            break
        knowledge.append(_source_from_chunk(c))
        used += len(c.text)
    sources = case_sources + knowledge
    allowed = {s["id"] for s in sources}

    def validate(data: dict) -> str | None:
        unknown = [c for c in data["citations"] if c not in allowed]
        inline = [c for c in re.findall(r"\[((?:KB-|CASE:)[^\]]+)\]", data["answer"]) if c not in allowed]
        if unknown or inline:
            return f"cites sources that were not supplied: {unknown + inline}"
        if not data["insufficient"] and not data["citations"]:
            return "an answer that is not marked insufficient must cite at least one supplied source"
        return None

    if not sources:
        result_data = {"answer": INSUFFICIENT, "citations": [], "inferences": [], "insufficient": True}
        return {**result_data, "sources": [], "provider": "local", "model": "none (no relevant source)",
                "cached": False, "notice": None, "ai_run_id": None}

    prompt = f"QUESTION: {question}\n\nSOURCES:\n" + "\n\n".join(
        safety.wrap_untrusted(s["id"], f"{s['title']} | {s['section']}\n{s['text'][:1800]}") for s in sources)
    res: AIResult = ai.run(
        db, task="grounded_answer", prompt_version=PROMPT_VERSION, prompt=prompt, schema=AnswerOut,
        instructions="Answer the question using only the sources. Put source ids in `citations` and inline in square "
                     "brackets. List interpretation that is not explicit in the sources under `inferences`. "
                     "Set insufficient=true if the sources do not answer the question.",
        local_fn=lambda: _extractive_answer(question, case_sources, knowledge), case_ref=case_ref,
        case_version=case_version, retrieved_refs=sorted(allowed), validator=validate, requested_by=requested_by)
    cited = set(res.data["citations"])
    return {**res.data, "sources": [{**s, "cited": s["id"] in cited, "text": s["text"][:900]} for s in sources],
            "provider": res.provider, "model": res.model, "cached": res.cached, "notice": res.notice,
            "ai_run_id": res.ai_run_id}


def _application_summary_local(app: Application, facts: dict, run: WorkflowRun | None) -> dict:
    d = facts["derived"]
    attention = ([f"Missing field: {x}" for x in d["missing_required_fields"]]
                 + [f"Missing document: {x}" for x in d["missing_documents"]]
                 + [f"Illegible: {x}" for x in d["illegible_documents"]]
                 + d["identity_mismatches"] + d["ownership_mismatches"] + d["contradictions"]
                 + [f"Duplicate: {x}" for x in d["all_duplicates"]] + d["coverage_violations"]
                 + d["referral_triggers"] + d["eligibility_violations"] + d["exposure_issues"])
    key = [f"Applicant: {app.applicant.full_name} ({app.applicant.applicant_ref})", f"Product: {app.product_line}",
           f"Documents on file: {', '.join(facts['documents']['present']) or 'none'}"]
    key += [f"{k.replace('_', ' ')}: {v}" for k, v in list(facts["coverage"].items())[:4] if k != "beneficiaries"]
    if run:
        key.append(f"Last evaluation: {run.final_status}")
    steps = []
    if d["missing_documents"] or d["missing_required_fields"] or d["illegible_documents"]:
        steps.append("Request the outstanding information from the applicant or agent.")
    if d["contradictions"] or d["identity_mismatches"] or d["all_duplicates"]:
        steps.append("A human reviewer should reconcile the conflicting or duplicate records.")
    if d["referral_triggers"] or d["eligibility_violations"]:
        steps.append("Route to an underwriter with the appropriate authority.")
    if not run:
        steps.append("Run the underwriting workflow.")
    if not steps:
        steps.append("Underwriter to review the simulated recommendation.")
    return {"headline": f"{app.application_number}: {app.product_line} application, "
                        f"{len(attention)} item(s) needing attention.",
            "key_facts": key, "attention_items": attention, "suggested_next_steps": steps}


def summarise_application(db: Session, ai: AIService, registry: Registry, app: Application,
                          requested_by: str) -> AIResult:
    facts = current_facts(db, app, registry)
    sources = application_case_sources(db, app, registry)
    prompt = "Summarise this synthetic application file.\n\n" + "\n\n".join(
        safety.wrap_untrusted(s["id"], f"{s['section']}\n{s['text'][:900]}") for s in sources)
    return ai.run(db, task="application_summary", prompt_version=PROMPT_VERSION, prompt=prompt, schema=SummaryOut,
                  instructions="Write a concise case summary for an underwriting processor. Do not recommend a "
                               "decision and do not change any scenario outcome.",
                  local_fn=lambda: _application_summary_local(app, facts, latest_run(db, app.id)),
                  case_ref=app.application_number, case_version=app.version,
                  retrieved_refs=[s["id"] for s in sources], requested_by=requested_by)


def summarise_claim(db: Session, ai: AIService, registry: Registry, claim: Claim, requested_by: str) -> AIResult:
    a = analyse(db, claim, registry)
    sources = claim_case_sources(db, claim, registry)

    def local() -> dict:
        key = [f"Claim type: {a['claim_type_name']}", f"Claimant: {claim.claimant_name}",
               f"Loss date: {claim.loss_date}"]
        if claim.data.get("loss_description"):
            key.append(f"Description: {claim.data['loss_description']}")
        for d in a["extracted"]:
            for f in ("estimated_amount", "claimed_value", "report_number", "photo_count"):
                if f in d["fields"]:
                    key.append(f"{f.replace('_', ' ')}: {d['fields'][f]} (from {d['doc_type']})")
        attention = ([f"Missing document: {x}" for x in a["missing_documents"]]
                     + [f"Missing information: {x}" for x in a["missing_fields"]]
                     + [f"Illegible: {x}" for x in a["illegible_documents"]] + a["inconsistencies"]
                     + a["security_warnings"] + [f"Possible duplicate: {x}" for x in a["possible_duplicates"]])
        steps = ["Request the missing documents."] if a["missing_documents"] else ["Assign to a human adjuster."]
        return {"headline": f"{claim.claim_number}: {a['claim_type_name']} claim, "
                            f"{len(a['present_documents'])} document type(s) on file. {DISCLAIMER}",
                "key_facts": key, "attention_items": attention, "suggested_next_steps": steps}

    prompt = "Summarise this synthetic claim file.\n\n" + "\n\n".join(
        safety.wrap_untrusted(s["id"], f"{s['section']}\n{s['text'][:900]}") for s in sources)
    return ai.run(db, task="claim_summary", prompt_version=PROMPT_VERSION, prompt=prompt, schema=SummaryOut,
                  instructions="Summarise the claim file for a claims processor. Never state whether the loss is "
                               "covered, who is liable, or what should be paid.",
                  local_fn=local, case_ref=claim.claim_number, case_version=claim.version,
                  retrieved_refs=[s["id"] for s in sources], requested_by=requested_by)


def ai_extract(db: Session, ai: AIService, text: str, case_ref: str, case_version: int, requested_by: str) -> AIResult:
    """AI extraction as an optional second opinion. Every value must be quoted from the document."""
    # the model only ever sees the redacted text, so quotes are checked against that
    normalised = " ".join(safety.redact(text)[0].split()).lower()

    def validate(data: dict) -> str | None:
        bad = [f["name"] for f in data["fields"] if " ".join(f["evidence_quote"].split()).lower() not in normalised]
        return f"evidence quotes not found in the document for: {bad}" if bad else None

    def local() -> dict:
        from app.services.documents.parser import detect_doc_type, parse_fields
        fields = parse_fields(text)
        return {"document_type": detect_doc_type(fields) or "unknown",
                "fields": [{"name": k, "value": v, "evidence_quote": v} for k, v in fields.items()
                           if k != "document_type"]}

    return ai.run(db, task="document_extraction", prompt_version=PROMPT_VERSION,
                  prompt="Extract fields from this document.\n\n" + safety.wrap_untrusted("document", text[:5000]),
                  schema=ExtractionOut, validator=validate, local_fn=local, case_ref=case_ref,
                  instructions="Extract factual fields (snake_case names). evidence_quote must be an exact substring "
                               "of the document.", case_version=case_version, requested_by=requested_by)


def explain_scenario(db: Session, ai: AIService, app: Application, run: WorkflowRun, scenario_id: str,
                     requested_by: str) -> AIResult | None:
    e = next((x for x in run.executions if x.scenario_id == scenario_id), None)
    if e is None:
        return None
    sid = f"CASE:{app.application_number}:{e.scenario_id}"
    text = (f"Scenario {e.sequence}: {e.scenario_name}\nOutcome: {e.outcome}\nRule: {e.rule_id} v{e.rule_version}\n"
            f"Reason: {e.reason}\nInputs: {e.inputs_evaluated}\nMissing: {e.missing_information}")

    def local() -> dict:
        extra = f" Outstanding: {', '.join(map(str, e.missing_information))}." if e.missing_information else ""
        return {"answer": f"{e.scenario_name} returned {e.outcome} under rule {e.rule_id or 'n/a'} "
                          f"(v{e.rule_version or 'n/a'}). {e.reason}{extra} [{sid}]",
                "citations": [sid], "inferences": [], "insufficient": False}

    return ai.run(db, task="explain_scenario", prompt_version=PROMPT_VERSION,
                  prompt="Explain this deterministic result in plain English.\n\n" + safety.wrap_untrusted(sid, text),
                  instructions="Explain the result. Do not question or alter the outcome. Cite the source id.",
                  schema=AnswerOut, local_fn=local, case_ref=app.application_number, case_version=app.version,
                  validator=lambda d: None if set(d["citations"]) <= {sid} else "unknown citation",
                  requested_by=requested_by)


class ObservationOut(BaseModel):
    observation: str
    evidence_quote: str
    source_id: str


class SecondLookOut(BaseModel):
    observations: list[ObservationOut]


class NoteOut(BaseModel):
    subject: str
    body: str


def second_look(db: Session, ai: AIService, registry: Registry, app: Application, requested_by: str) -> AIResult:
    """Advisory only: possible inconsistencies the configured rules do not test. Never changes an outcome."""
    sources = application_case_sources(db, app, registry)
    by_id = {s["id"]: " ".join(safety.redact(s["text"])[0].split()).lower() for s in sources}

    def validate(data: dict) -> str | None:
        for o in data["observations"]:
            text = by_id.get(o["source_id"])
            if text is None or " ".join(o["evidence_quote"].split()).lower() not in text:
                return "every observation needs a supplied source_id and an exact quote from that source"
        return None

    def local() -> dict:
        # without an LLM: report differences between documents that no configured rule compares
        out = []
        seen: dict[str, tuple[str, str]] = {}
        for doc in sorted(app.documents, key=lambda d: d.id):
            fields, _ = effective_fields(doc)
            sid = f"CASE:{app.application_number}:{doc.document_ref}"
            for key in ("address", "date_of_birth", "full_name", "property_address", "vin"):
                value = fields.get(key)
                if not value:
                    continue
                if key in seen and " ".join(value.lower().split()) != " ".join(seen[key][0].lower().split()):
                    out.append({"observation": f"'{key.replace('_', ' ')}' differs between documents "
                                               f"({seen[key][1]} and {doc.doc_type}).",
                                "evidence_quote": f"{key}: {value}", "source_id": sid})
                seen.setdefault(key, (value, doc.doc_type))
        return {"observations": out}

    prompt = "Review this synthetic file.\n\n" + "\n\n".join(
        safety.wrap_untrusted(s["id"], s["text"][:900]) for s in sources)
    return ai.run(db, task="second_look", prompt_version=PROMPT_VERSION, prompt=prompt, schema=SecondLookOut,
                  instructions="List possible inconsistencies or oddities a human should check that are not already "
                               "listed as issues. Quote exact text. Do not judge eligibility. Return an empty list "
                               "if there are none.",
                  local_fn=local, validator=validate, case_ref=app.application_number, case_version=app.version,
                  retrieved_refs=sorted(by_id), requested_by=requested_by)


def draft_review_note(db: Session, ai: AIService, registry: Registry, app: Application, requested_by: str) -> AIResult:
    run = latest_run(db, app.id)
    facts = current_facts(db, app, registry)
    summary = _application_summary_local(app, facts, run)
    findings = [f"{e.scenario_id} {e.scenario_name}: {e.outcome}. {e.reason}" for e in (run.executions if run else [])
                if e.counts_in_run and e.outcome in ("REFER", "FAIL", "PENDING_EVIDENCE")]

    def local() -> dict:
        body = [f"File {app.application_number} ({app.product_line}, synthetic).",
                f"Simulated workflow result: {run.final_status if run else 'not yet run'}.", ""]
        body += ["Points reviewed:"] + [f"- {x}" for x in findings or ["No referral, adverse or pending results."]]
        body += ["", "Outstanding items:"] + [f"- {x}" for x in summary["attention_items"] or ["None."]]
        body += ["", "Reviewer assessment: [to be completed by the reviewer]"]
        return {"subject": f"Review note - {app.application_number}", "body": "\n".join(body)}

    prompt = "Draft a note.\n\n" + safety.wrap_untrusted("case", "\n".join(findings + summary["attention_items"])
                                                         or "No open items.")
    return ai.run(db, task="draft_review_note", prompt_version=PROMPT_VERSION, prompt=prompt, schema=NoteOut,
                  instructions="Draft a short factual underwriting file note. Leave the assessment for the human. "
                               "Do not recommend approval or decline.",
                  local_fn=local, case_ref=app.application_number, case_version=app.version, requested_by=requested_by)

"""Supervisor Insights: what people ask, what the KCs miss, and what to fix first.

Reads the question log only (redacted question, outcome, KC references, rating). It never reads KC text or answers.
Questions are grouped by meaning: answered ones by the KC step that answered them, unanswered ones by word overlap.
"""
from __future__ import annotations

import csv
import io
import re
from collections import Counter, defaultdict
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import QuestionLog, utcnow
from app.services.kc import library as kclib

REFUSED = ("off_topic", "blocked")
MIN_ASKS_FOR_ACTION = 3          # fewer asks than this is noise, not a trend
LOW_HELPFUL = 0.6                # below this share of thumbs-up a step needs attention
MIN_RATINGS = 3
_STOP = {"the", "a", "an", "is", "are", "do", "does", "did", "i", "we", "you", "to", "of", "for", "in", "on", "what",
         "how", "can", "please", "my", "it", "this", "that", "if", "when", "where", "which", "with", "and", "or"}


def _tokens(text: str) -> frozenset[str]:
    return frozenset(w for w in re.findall(r"[a-z0-9]+", text.casefold()) if w not in _STOP and len(w) > 1)


def _rows(db: Session, days: int, offset_days: int = 0) -> list[QuestionLog]:
    end = utcnow() - timedelta(days=offset_days)
    start = end - timedelta(days=days)
    return list(db.scalars(select(QuestionLog).where(QuestionLog.created_at >= start, QuestionLog.created_at < end)
                           .order_by(QuestionLog.id)))


def _pct(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def summary(db: Session, days: int = 30) -> dict:
    now, before = _rows(db, days), _rows(db, days, offset_days=days)

    def stats(rows: list[QuestionLog]) -> dict:
        real = [r for r in rows if r.outcome not in ("smalltalk",)]
        out = Counter(r.outcome for r in real)
        up = sum(1 for r in real if r.feedback == "up")
        down = sum(1 for r in real if r.feedback == "down")
        in_scope = out["answered"] + out["not_covered"] + out["stopped"]
        return {"questions": len(real), "answered": out["answered"], "not_covered": out["not_covered"],
                "off_topic": out["off_topic"], "blocked": out["blocked"],
                "answered_pct": _pct(out["answered"], in_scope), "not_covered_pct": _pct(out["not_covered"], in_scope),
                "helpful_pct": _pct(up, up + down), "rated": up + down,
                "people": len({r.username for r in real})}

    cur, prev = stats(now), stats(before)
    daily: dict[str, int] = defaultdict(int)
    for r in now:
        daily[r.created_at.date().isoformat()] += 1
    return {"days": days, "current": cur, "previous": prev,
            "daily": [{"date": d, "questions": n} for d, n in sorted(daily.items())]}


def themes(db: Session, days: int = 30) -> list[dict]:
    """Questions grouped by meaning, most asked first."""
    groups: dict[str, list[QuestionLog]] = defaultdict(list)
    clusters: list[tuple[str, frozenset[str]]] = []  # (key, tokens) for unanswered questions
    for r in _rows(db, days):
        if r.outcome in REFUSED or r.outcome == "smalltalk":
            continue
        if r.outcome in ("answered", "stopped") and r.kc_id:
            groups[f"{r.kc_id}#{r.step}" if r.step else r.kc_id].append(r)
            continue
        tokens = _tokens(r.question)
        best = max(clusters, key=lambda c: len(tokens & c[1]) / max(1, len(tokens | c[1])), default=None)
        if best and tokens and len(tokens & best[1]) / len(tokens | best[1]) >= 0.5:
            groups[best[0]].append(r)
        else:
            key = f"gap:{r.normalized or r.id}"
            clusters.append((key, tokens))
            groups[key].append(r)
    out = []
    for key, rows in groups.items():
        gap = key.startswith("gap:")
        common = Counter(r.question.strip() for r in rows).most_common()
        up = sum(1 for r in rows if r.feedback == "up")
        down = sum(1 for r in rows if r.feedback == "down")
        kc = None if gap else kclib.get(rows[0].kc_id or "")
        out.append({
            "key": key, "kind": "gap" if gap else "answered", "label": common[0][0][:140],
            "kc_id": None if gap else rows[0].kc_id, "step": None if gap else rows[0].step,
            "kc_title": kc.title if kc else None,
            "asked": len(rows), "people": len({r.username for r in rows}),
            "helpful_pct": _pct(up, up + down), "rated": up + down, "down": down,
            "phrasings": [q for q, _ in common[:6]], "last_asked": max(r.created_at for r in rows).isoformat(),
            "reasons": dict(Counter(r.reason for r in rows if r.reason))})
    return sorted(out, key=lambda t: (-t["asked"], -t["people"]))


def heatmap(db: Session, kc_id: str, days: int = 30) -> dict:
    kc = kclib.get(kc_id)
    counts = Counter(r.step for r in _rows(db, days) if r.kc_id == kc_id and r.step and r.outcome in ("answered", "stopped"))
    steps = [{"step": s["step"], "asked": counts.get(s["step"], 0)} for s in (kc.steps if kc else [])]
    return {"kc_id": kc_id, "title": kc.title if kc else None, "steps": steps, "max": max([s["asked"] for s in steps], default=0)}


def kcs_with_questions(db: Session, days: int = 30) -> list[dict]:
    seen = Counter(r.kc_id for r in _rows(db, days) if r.kc_id)
    return [{"kc_id": k, "title": (kclib.get(k).title if kclib.get(k) else k), "asked": n} for k, n in seen.most_common()]


def queue(db: Session, days: int = 30) -> list[dict]:
    """Suggested KC work, biggest first. These are suggestions only: a KC owner reviews and approves any change."""
    items: list[dict] = []
    for t in themes(db, days):
        if t["asked"] < MIN_ASKS_FOR_ACTION:
            continue
        if t["kind"] == "gap":
            items.append({"priority": "high" if t["asked"] >= 10 or t["people"] >= 5 else "medium",
                          "type": "new_kc", "theme": t["key"], "asked": t["asked"], "people": t["people"],
                          "title": f"Write a KC for: “{t['label']}”",
                          "draft": ("Draft outline: purpose, systems used, numbered steps with IF/THEN branches, and "
                                    "`asked_as` phrasings taken from: " + "; ".join(t["phrasings"][:4]) + ".")})
            continue
        ref = f"{t['kc_id']} step {t['step']}" if t["step"] else t["kc_id"]
        if t["helpful_pct"] is not None and t["rated"] >= MIN_RATINGS and t["helpful_pct"] < LOW_HELPFUL * 100:
            reasons = ", ".join(f"{k}: {v}" for k, v in t["reasons"].items()) or "no reason given"
            items.append({"priority": "high", "type": "clarify_step", "theme": t["key"], "asked": t["asked"],
                          "people": t["people"],
                          "title": f"Clarify {ref} ({t['helpful_pct']:.0f}% helpful)",
                          "draft": f"{t['down']} of {t['rated']} ratings were thumbs-down ({reasons}). "
                                   f"Re-read the step against what people ask: " + "; ".join(t["phrasings"][:3]) + "."})
        kc = kclib.get(t["kc_id"] or "")
        step = next((s for s in (kc.steps if kc else []) if s["step"] == t["step"]), None)
        known = {" ".join(sorted(_tokens(a))) for a in (step or {}).get("asked_as", [])}
        fresh = [p for p in t["phrasings"] if " ".join(sorted(_tokens(p))) not in known][:4]
        if step is not None and len(fresh) >= 2:
            items.append({"priority": "low", "type": "asked_as", "theme": t["key"], "asked": t["asked"],
                          "people": t["people"], "title": f"Add {len(fresh)} phrasings to `asked_as` on {ref}",
                          "draft": "asked_as:\n" + "\n".join(f"  - {p}" for p in fresh)})
    order = {"high": 0, "medium": 1, "low": 2}
    return sorted(items, key=lambda i: (order[i["priority"]], -i["asked"]))


def questions(db: Session, theme: str, days: int, reveal: bool) -> list[dict]:
    """The questions inside one theme. Names only when the supervisor explicitly asked to see them."""
    wanted = next((t for t in themes(db, days) if t["key"] == theme), None)
    if not wanted:
        return []
    rows = [r for r in _rows(db, days) if r.outcome not in REFUSED + ("smalltalk",)
            and ((wanted["kind"] == "answered" and r.kc_id == wanted["kc_id"] and r.step == wanted["step"])
                 or (wanted["kind"] == "gap" and _tokens(r.question) and r.outcome in ("not_covered", "answered", "stopped")
                     and (len(_tokens(r.question) & _tokens(wanted["label"])) / max(1, len(_tokens(r.question) | _tokens(wanted["label"]))) >= 0.5)))]
    return [{"when": r.created_at.isoformat(), "question": r.question, "feedback": r.feedback, "reason": r.reason,
             **({"user": r.username} if reveal else {})} for r in reversed(rows[-200:])]


def export_csv(db: Session, days: int) -> str:
    """Themes only: no names, no individual questions."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["theme", "type", "kc_id", "step", "asked", "people", "helpful_pct", "ratings", "last_asked"])
    for t in themes(db, days):
        w.writerow([_safe(t["label"]), t["kind"], t["kc_id"] or "", t["step"] or "", t["asked"], t["people"],
                    t["helpful_pct"] if t["helpful_pct"] is not None else "", t["rated"], t["last_asked"]])
    return buf.getvalue()


def _safe(value: str) -> str:
    """A spreadsheet runs a cell that starts with = + - or @ as a formula."""
    return "'" + value if value[:1] in "=+-@\t\r" else value

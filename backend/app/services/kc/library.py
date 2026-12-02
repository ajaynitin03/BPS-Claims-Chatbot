"""Loads and validates KC articles (*.kc.yaml) and offers the Confluence-style search over them.

One KC file feeds three things: the Confluence viewer in the simulator, the assistant's knowledge base and the
simulator's answer key (which only refers to KC step numbers). Editing the KC changes all three.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

from app.core.config import get_settings

REQUIRED = ("kc_id", "title", "process", "product_line", "version", "status", "effective_date", "synthetic", "steps")
STOP = set("a an and any are as at be by can do does for from how i if in is it of on or the to what when where which with you".split())


class KCError(ValueError):
    pass


@dataclass(frozen=True)
class KC:
    kc_id: str
    title: str
    process: str
    product_line: str
    version: str
    status: str
    effective_date: date
    synthetic: bool
    placeholder: bool
    systems: list[str]
    keywords: list[str]
    summary: str
    steps: list[dict]
    screens: list[dict]
    path: str
    sha256: str
    _by_no: dict = field(default_factory=dict, repr=False, compare=False)

    def step(self, number: int) -> dict | None:
        return self._by_no.get(number)

    def step_text(self, number: int) -> str:
        s = self.step(number)
        return render_step(s) if s else ""

    def numbers(self) -> list[int]:
        return [s["step"] for s in self.steps]

    def public(self) -> dict:
        """What the Confluence page shows."""
        return {"kc_id": self.kc_id, "title": self.title, "process": self.process, "version": self.version,
                "effective_date": self.effective_date.isoformat(), "summary": self.summary, "systems": self.systems,
                "steps": self.steps, "screens": self.screens}


def render_step(step: dict) -> str:
    """One step as plain text: the instruction, then each IF / THEN branch."""
    parts = [step["text"].strip()] if step.get("text") else []
    for b in step.get("branches", []):
        then = " ".join(t.strip() for t in b.get("then", []))
        line = f"IF {b['if'].strip()}" + (f" THEN {then}" if then else "")
        if b.get("continue_to"):
            line += f" Continue to Step {b['continue_to']}."
        elif not then:
            line += " THEN no extra action; continue with the next step."
        parts.append(line)
    return " ".join(parts)


SYSTEM_NAMES = {"enterprise worklist": "EWL"}


def _screen(s: dict) -> dict:
    """A screen with the words people use for it: the system ("EWL") and the page ("work item details")."""
    name = str(s["name"])
    head, _, rest = name.partition(" - ")
    system = str(s.get("system") or SYSTEM_NAMES.get(head.strip().lower(), head.strip()))
    page = rest.strip() or ("worklist" if head.strip().lower() == "enterprise worklist" else name.strip().lower())
    if s.get("system") and not rest:
        page = name.strip().lower()
    return {"id": str(s["id"]), "name": name, "system": system, "page": page,
            "callouts": [str(c) for c in s.get("callouts", [])]}


def where(screen: dict) -> str:
    """"EWL, work item details page": where to look, with no screen number."""
    return f"{screen['system']}, {screen['page']} page"


def parse_kc(raw: str, path: str = "") -> KC:
    data = yaml.safe_load(raw)
    if not isinstance(data, dict):
        raise KCError("the file is not a YAML mapping")
    missing = [k for k in REQUIRED if k not in data]
    if missing:
        raise KCError(f"missing {missing}")
    steps = data["steps"]
    if not isinstance(steps, list) or not steps:
        raise KCError("steps must be a non-empty list")
    seen = 0
    by_no: dict[int, dict] = {}
    for s in steps:
        no = s.get("step")
        if not isinstance(no, int) or no <= seen:
            raise KCError(f"step numbers must be increasing whole numbers (problem near {no!r})")
        seen = no
        if not s.get("text") and not s.get("branches"):
            raise KCError(f"step {no} has neither text nor branches")
        for b in s.get("branches", []):
            if not b.get("if"):
                raise KCError(f"step {no} has a branch without an 'if'")
            if not isinstance(b.get("then", []), list):
                raise KCError(f"step {no}: 'then' must be a list")
        asked = s.get("asked_as", [])
        if not isinstance(asked, list) or not all(isinstance(a, str) and a.strip() for a in asked):
            raise KCError(f"step {no}: 'asked_as' must be a list of questions")
        by_no[no] = s
    screen_ids = set()
    for sc in data.get("screens") or []:
        if "id" not in sc or "name" not in sc:
            raise KCError("every screen needs an id and a name")
        screen_ids.add(str(sc["id"]))
    for s in steps:
        unknown = [str(x) for x in s.get("screens", []) if str(x) not in screen_ids]
        if unknown:
            raise KCError(f"step {s['step']} refers to unknown screen(s) {', '.join(unknown)}")
    eff = data["effective_date"]
    eff = eff if isinstance(eff, date) else date.fromisoformat(str(eff))
    return KC(
        kc_id=str(data["kc_id"]), title=str(data["title"]), process=str(data["process"]),
        product_line=str(data["product_line"]), version=str(data["version"]), status=str(data["status"]),
        effective_date=eff, synthetic=bool(data["synthetic"]), placeholder=bool(data.get("placeholder", False)),
        systems=[str(x) for x in data.get("systems", [])], keywords=[str(x) for x in data.get("keywords", [])],
        summary=str(data.get("summary", "")).strip(), steps=steps,
        screens=[_screen(s) for s in data.get("screens") or []],
        path=path, sha256=hashlib.sha256(raw.encode()).hexdigest(), _by_no=by_no)


def load_directory(directory: Path) -> tuple[dict[str, KC], list[str]]:
    """Every KC in the folder. A broken file is reported, never silently skipped."""
    library: dict[str, KC] = {}
    errors: list[str] = []
    for p in sorted(directory.rglob("*.kc.yaml")):
        try:
            kc = parse_kc(p.read_text(encoding="utf-8"), p.relative_to(directory.parent).as_posix()
                          if directory.parent in p.parents else p.name)
        except Exception as e:  # noqa: BLE001 - report, do not hide
            errors.append(f"{p.name}: {e}")
            continue
        if kc.kc_id in library:
            errors.append(f"{p.name}: duplicate kc_id {kc.kc_id}")
            continue
        library[kc.kc_id] = kc
    return library, errors


@lru_cache
def _cached(directory: str) -> tuple[dict[str, KC], list[str]]:
    return load_directory(Path(directory))


def library() -> dict[str, KC]:
    return _cached(str(get_settings().knowledge_dir / "kc"))[0]


def reload_library() -> None:
    _cached.cache_clear()


def get(kc_id: str) -> KC | None:
    return library().get(kc_id)


# ---- Confluence-style search -----------------------------------------------------------------------------

def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9&]+", text.lower()) if t not in STOP and len(t) > 1]


def _stem(t: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if t.endswith(suf) and len(t) - len(suf) >= 3:
            return t[: -len(suf)]
    return t


def search(query: str, limit: int = 10) -> list[dict]:
    kcs = list(library().values())
    terms = [_stem(t) for t in _tokens(query)]
    if not terms:
        return [_hit(k, 0.0, "") for k in sorted(kcs, key=lambda k: k.title)][:limit]
    hits = []
    for k in kcs:
        title = " ".join(_stem(t) for t in _tokens(k.title))
        kw = " ".join(_stem(t) for t in _tokens(" ".join(k.keywords) + " " + k.process))
        summary = " ".join(_stem(t) for t in _tokens(k.summary))
        score, snippet, best = 0.0, "", 0
        for t in set(terms):
            score += 4 * (t in title) + 3 * (t in kw) + 1 * (t in summary)
        for s in k.steps:
            text = render_step(s)
            body = " ".join(_stem(t) for t in _tokens(text))
            n = sum(1 for t in set(terms) if t in body)
            if n:
                score += 0.5 * n
                if n > best:  # show the step that matches the most words
                    best, snippet = n, f"Step {s['step']}: {text}"
        if score > 0:
            hits.append(_hit(k, score, snippet))
    hits.sort(key=lambda h: (-h["score"], h["title"]))
    return hits[:limit]


def _hit(k: KC, score: float, snippet: str) -> dict:
    return {"kc_id": k.kc_id, "title": k.title, "summary": k.summary, "process": k.process,
            "version": k.version, "score": round(score, 2), "snippet": snippet[:240]}


# ---- chunks for the assistant's knowledge base -----------------------------------------------------------

def step_locations(kc: KC, step: dict) -> list[dict]:
    return _locations(kc, step)


def _locations(kc: KC, step: dict) -> list[dict]:
    by_id = {sc["id"]: sc for sc in kc.screens}
    return [by_id[str(i)] for i in step.get("screens", []) if str(i) in by_id]


def step_where(kc: KC, step: dict) -> str:
    """" Where to do it: in EWL, work item details page (on-screen instruction)." or "" when no place is linked."""
    places = _locations(kc, step)
    if not places:
        return ""
    return " Where to do it: " + "; ".join(
        f"in {where(p)}" + (" (" + "; ".join(c.rstrip(".") for c in p["callouts"]) + ")" if p["callouts"] else "")
        for p in places) + "."


def chunks(kc: KC) -> list[tuple[str, str]]:
    """(heading, text) pairs: an overview, one per step, one per screen with an on-screen instruction.

    Nothing here mentions a screen number, because people do not know them. A step says where to do it ("In EWL, on the
    work item details page") and carries the on-screen instruction, so a question about how to do something finds the
    step, the place and the instruction together.
    """
    systems = ", ".join(kc.systems)
    out = [("Overview", f"{kc.kc_id} {kc.title}. {kc.summary} Systems used: {systems}. "
                        f"The article has steps {kc.numbers()[0]} to {kc.numbers()[-1]}.")]
    for s in kc.steps:
        text = f"{kc.kc_id} Step {s['step']}: {render_step(s)}"
        text += step_where(kc, s)
        if s.get("asked_as"):
            text += " People ask: " + "; ".join(a.strip().rstrip("?") for a in s["asked_as"]) + "."
        out.append((f"Step {s['step']}", text))
    for sc in kc.screens:
        if sc["callouts"]:
            out.append((f"{sc['system']}: {sc['page']} page",
                        f"{kc.kc_id} In {where(sc)}. On-screen instruction: " + "; ".join(c.rstrip(".") for c in sc["callouts"]) + "."))
    return out


# ---- questions an SME has said a step answers --------------------------------------------------------------

def match_asked(query: str, only: set[str] | None = None, threshold: float = 0.6) -> list[tuple[KC, int, float]]:
    """Steps whose `asked_as` wording is close to the question, best first.

    "how do you open a member account" is the same question as "how do I open the member account", so it goes to
    Step 5 whatever else the word search finds. Only approved KCs are looked at.
    """
    q = {_stem(t) for t in _tokens(query)}
    if not q:
        return []
    found: list[tuple[KC, int, float]] = []
    for kc in library().values():
        if kc.placeholder or kc.status != "approved" or (only is not None and kc.kc_id not in only):
            continue
        for step in kc.steps:
            best = 0.0
            for phrase in step.get("asked_as", []):
                a = {_stem(t) for t in _tokens(phrase)}
                if a:
                    score = len(q & a) / len(q | a)
                    if len(a) >= 3 and a <= q:  # every word of the SME's phrasing is in the question, plus extra detail
                        score = max(score, 0.7)
                    best = max(best, score)
            if best >= threshold:
                found.append((kc, step["step"], best))
    return sorted(found, key=lambda f: (-f[2], f[1]))

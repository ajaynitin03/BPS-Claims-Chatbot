"""Checks a trainee's actions against a scenario and scores the run. Pure functions: no database, no clock.

Events are replayed from the start each time, so the state is never stored: the list of actions IS the state.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from app.services.kc.library import KC
from app.services.simulator.config import Item, Scenario

NEUTRAL_PREFIXES = ("nav.", "kc.", "story.")  # moving around, reading the KC and answering a story moment are never marked right or wrong
MOMENT_ACTION = "story.moment"


# ---- comparing what was entered with what is expected ---------------------------------------------------

def norm(value) -> str:  # noqa: ANN001
    s = "" if value is None else str(value)
    s = s.replace(" ", " ").replace("“", '"').replace("”", '"').replace("’", "'")
    s = re.sub(r"\s+", " ", s).strip().casefold()
    return s.strip(" .\"'")


def _number(text: str) -> float | None:
    m = re.search(r"-?\d+(?:\.\d+)?", text or "")
    return float(m.group()) if m else None


def match_value(expected, got) -> float:  # noqa: ANN001
    """1.0 for a match, 0.5 for text that is close but not word for word, otherwise 0.0."""
    if isinstance(expected, dict):
        if "contains" in expected:
            return 1.0 if norm(expected["contains"]) in norm(got) else 0.0
        if "fuzzy" in expected:
            ratio = SequenceMatcher(None, norm(expected["fuzzy"]), norm(got)).ratio()
            return 1.0 if ratio >= 0.97 else 0.5 if ratio >= 0.85 else 0.0
        return 0.0
    want = norm(expected)
    if re.fullmatch(r"-?\d+(?:\.\d+)?", want) and want.lstrip("0") != "" and "." in want:
        n = _number(str(got))
        return 1.0 if n is not None and abs(n - float(want)) < 0.005 else 0.0
    return 1.0 if want == norm(got) else 0.0


def item_credit(item: Item, value: dict | None) -> tuple[float, dict[str, float]]:
    if not item.expect:
        return 1.0, {}
    value = value or {}
    fields = {k: match_value(exp, value.get(k)) for k, exp in item.expect.items()}
    return sum(fields.values()) / len(fields), fields


def status_for(credit: float) -> str:
    return "correct" if credit >= 1.0 else "incorrect" if credit <= 0.0 else "partial"


def describe(expected) -> str:  # noqa: ANN001
    if isinstance(expected, dict):
        return str(expected.get("fuzzy") or expected.get("contains") or "")
    return str(expected)


# ---- replaying the actions -----------------------------------------------------------------------------

@dataclass
class Resolved:
    item_id: str
    credit: float
    fields: dict
    value: dict | None
    skipped: bool = False


@dataclass
class State:
    resolved: dict[str, Resolved] = field(default_factory=dict)
    wrong_actions: int = 0
    kc_lookups: int = 0
    done: bool = False
    moments: dict[str, str] = field(default_factory=dict)  # moment id -> the choice id picked


@dataclass
class Outcome:
    kind: str  # info | graded | retry | unexpected
    item: Item | None = None
    credit: float = 0.0
    status: str = ""
    skipped: list[str] = field(default_factory=list)
    effect: dict = field(default_factory=dict)
    next_item: Item | None = None


def effect_for(scenario: Scenario, action: str, value: dict | None) -> dict:
    """What the simulated system shows in response, whether or not the action was the right one."""
    h = scenario.hidden
    value = value or {}
    out: dict = {}
    if action == "document.rescan":
        out = {"document_member_no": h.get("rescan", {}).get("document_member_no")}
    elif action == "iso.lookup":
        phys = scenario.public["addresses"]["physical"]
        same = all(norm(value.get(k)) == norm(phys[k]) for k in ("line1", "city", "state", "zip"))
        out = {"results": h["iso"]} if same else {"not_found": True}
    elif action == "renewal.submit":
        out = {"policy_status": h.get("submit", {}).get("policy_status", "Renewed")}
    elif action == "ticket.raise":
        out = {"ticket_no": h.get("ticket", {}).get("ticket_no", "INC0000001")}
    out.update(scenario.effects.get(action, {}))
    return out


def _next_unresolved(scenario: Scenario, state: State) -> Item | None:
    return next((i for i in scenario.items if i.id not in state.resolved), None)


def pending_moment(scenario: Scenario, state: State) -> dict | None:
    """The first story moment whose step is done and that has not been answered yet."""
    for m in (scenario.story or {}).get("moments", []):
        if m["after"] in state.resolved and m["id"] not in state.moments:
            return scenario.moment_public(m["id"])
    return None


def moment_error(scenario: Scenario, state: State, value: dict | None) -> str | None:
    """Why an answer to a moment cannot be accepted, or None. The first answer stands."""
    value = value or {}
    m = next((x for x in (scenario.story or {}).get("moments", []) if x["id"] == value.get("moment")), None)
    if m is None:
        return "That moment is not part of this case."
    if m["after"] not in state.resolved:
        return "That moment has not happened yet."
    if m["id"] in state.moments:
        return "That moment was already answered."
    if value.get("choice") not in [c["id"] for c in m["choices"]]:
        return "That is not one of the choices."
    return None


def moment_feedback(scenario: Scenario, moment_id: str, choice_id: str) -> dict:
    m = next(x for x in scenario.story["moments"] if x["id"] == moment_id)
    c = next(x for x in m["choices"] if x["id"] == choice_id)
    best = next(x for x in m["choices"] if x["care"] == max(y["care"] for y in m["choices"]))
    return {"care": c["care"], "max": best["care"], "why": c["why"], "best": best["text"] if c["care"] < best["care"] else None}


def care_result(scenario: Scenario, state: State) -> dict | None:
    """How the trainee handled the human side of the case. Reported on its own: it never changes the pass or fail."""
    story = scenario.story
    if not story:
        return None
    rows, got, top = [], 0, 0
    for m in story["moments"]:
        best = max(c["care"] for c in m["choices"])
        picked = next((c for c in m["choices"] if c["id"] == state.moments.get(m["id"])), None)
        got += picked["care"] if picked else 0
        top += best
        rows.append({"id": m["id"], "prompt": m["prompt"], "answered": picked is not None,
                     "chosen": picked["text"] if picked else None, "care": picked["care"] if picked else 0, "max": best,
                     "why": picked["why"] if picked else "This moment was not answered.",
                     "best": next(c["text"] for c in m["choices"] if c["care"] == best)})
    pct = round(100 * got / top) if top else 0
    label = "Steady and kind" if pct >= 85 else "Good, with room to be warmer" if pct >= 55 else "Needs another look"
    return {"score": pct, "label": label, "moments": rows, "who": story["who"], "headline": story["headline"],
            "purpose": story["purpose"], "closing": story.get("closing", "")}


def apply_action(scenario: Scenario, state: State, action: str, value: dict | None) -> Outcome:
    effect = effect_for(scenario, action, value)
    if action.startswith(NEUTRAL_PREFIXES):
        if action.startswith("kc."):
            state.kc_lookups += 1
        elif action == MOMENT_ACTION and moment_error(scenario, state, value) is None:
            state.moments[str(value["moment"])] = str(value["choice"])
        return Outcome("info", effect=effect, next_item=_next_unresolved(scenario, state))
    by_action = {i.action: i for i in scenario.items}
    item = by_action.get(action)
    if item is None:
        state.wrong_actions += 1
        return Outcome("unexpected", effect=effect, next_item=_next_unresolved(scenario, state))
    if item.id in state.resolved:  # doing something again: neither credit nor penalty
        credit, _ = item_credit(item, value)
        return Outcome("retry", item, credit, status_for(credit), effect=effect,
                       next_item=_next_unresolved(scenario, state))
    skipped: list[str] = []
    for earlier in scenario.items:
        if earlier.id == item.id:
            break
        if earlier.id not in state.resolved:
            state.resolved[earlier.id] = Resolved(earlier.id, 0.0, {}, None, skipped=True)
            skipped.append(earlier.id)
    credit, fields = item_credit(item, value)
    state.resolved[item.id] = Resolved(item.id, credit, fields, value)
    if item.ends_session:
        state.done = True
    return Outcome("graded", item, credit, status_for(credit), skipped, effect, _next_unresolved(scenario, state))


def replay(scenario: Scenario, events: list[tuple[str, dict | None]]) -> State:
    state = State()
    for action, value in events:
        apply_action(scenario, state, action, value)
    return state


# ---- the result ----------------------------------------------------------------------------------------

def grade(scenario: Scenario, state: State, kc: KC | None = None) -> dict:
    cfg = scenario.scoring
    total = sum(i.weight for i in scenario.items)
    earned = 0.0
    rows, critical_failed, critical_weak = [], [], []
    # A critical step fails the run when it was skipped or mostly wrong. One slip inside a step that was otherwise
    # right (a typo in one of five fields) costs points but does not fail the whole attempt.
    critical_floor = float(cfg.get("critical_min_credit", 0.5))
    for it in scenario.items:
        r = state.resolved.get(it.id)
        credit = r.credit if r else 0.0
        status = "missed" if r is None else "skipped" if r.skipped else status_for(credit)
        earned += it.weight * credit
        if it.critical and credit < critical_floor:
            critical_failed.append(it.id)
        elif it.critical and credit < 1.0:
            critical_weak.append(it.id)
        rows.append({
            "id": it.id, "label": it.label, "status": status, "credit": round(credit, 2), "weight": it.weight,
            "earned": round(it.weight * credit, 2), "critical": it.critical,
            "kc": [{"step": n, "text": kc.step_text(n) if kc else ""} for n in it.kc],
            "expected": {k: describe(v) for k, v in it.expect.items()},
            "entered": (r.value or {}) if r else {},
            "fields": {k: round(v, 2) for k, v in (r.fields if r else {}).items()},
        })
    penalty = min(cfg.get("max_penalty", 20), state.wrong_actions * cfg.get("penalty_per_wrong_action", 2))
    score = max(0, round(100 * earned / total - penalty)) if total else 0
    pass_mark = cfg.get("pass_mark", 80)
    fails_on_critical = cfg.get("critical_steps_fail_run", True) and bool(critical_failed)
    care = care_result(scenario, state)
    return {"care": care, "score": score, "pass_mark": pass_mark, "passed": score >= pass_mark and not fails_on_critical,
            "failed_on_critical": fails_on_critical, "critical_failed": critical_failed, "critical_weak": critical_weak,
            "wrong_actions": state.wrong_actions, "penalty": penalty, "earned": round(earned, 2), "total": total,
            "kc_lookups": state.kc_lookups, "items": rows, "completed": state.done}

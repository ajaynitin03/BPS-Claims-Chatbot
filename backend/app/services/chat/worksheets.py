"""What a checklist says: what is done, what is left, what to do next."""
from __future__ import annotations

from app.models import Worksheet
from app.services.chat import steps
from app.services.rules.registry import Registry

CHECKED = {"ok", "pending", "risk", "fast"}
STATE_WORDS = {"ok": "checked, fine", "doubt": "has a doubt", "pending": "waiting for information",
               "risk": "flagged as a risk", "fast": "passed on the fast track", "": "not checked yet"}


def summary(registry: Registry, w: Worksheet) -> dict:
    applicable = [s.sequence for s in registry.workflow.scenarios if steps.applies(s, w.product_line)]
    state = {n: w.steps.get(str(n), {}).get("state", "") for n in applicable}
    fast = state.get(1) == "fast"
    needed = [1] if fast else applicable
    open_steps = [n for n in needed if state[n] not in CHECKED]
    return {"total": len(needed), "done": len(needed) - len(open_steps), "open": open_steps,
            "next": open_steps[0] if open_steps else None, "fast_track": fast,
            "doubts": [n for n in needed if state[n] == "doubt"],
            "waiting": [n for n in needed if state[n] == "pending"],
            "risks": [n for n in needed if state[n] == "risk"]}


def _names(registry: Registry) -> dict[int, str]:
    return {s.sequence: s.name for s in registry.workflow.scenarios}


def describe(registry: Registry, w: Worksheet) -> str:
    """The checklist as plain lines, given to the assistant as a source."""
    s, names = summary(registry, w), _names(registry)
    lines = [f"Case {w.case_ref}, product {w.product_line}. {s['done']} of {s['total']} steps checked."]
    if s["fast_track"]:
        lines.append("Step 1 passed on the fast track, so no further steps are needed.")
    elif s["next"]:
        lines.append(f"Next step to do: step {s['next']} ({names[s['next']]}).")
        lines.append("Not checked yet: " + ", ".join(f"step {n} {names[n]}" for n in s["open"]) + ".")
    else:
        lines.append("Every step has been checked. It can be sent to the underwriter.")
    for number, entry in sorted(w.steps.items(), key=lambda x: int(x[0])):
        note = f" Note: {entry['note']}" if entry.get("note") else ""
        lines.append(f"Step {number} {names[int(number)]}: {STATE_WORDS[entry.get('state', '')]}.{note}")
    return "\n".join(lines)


def handover_note(registry: Registry, w: Worksheet, comment: str) -> str:
    s, names = summary(registry, w), _names(registry)

    def listed(numbers: list[int]) -> str:
        return "; ".join(f"{n}. {names[n]}" + (f" ({w.steps[str(n)]['note']})" if w.steps.get(str(n), {}).get("note")
                                               else "") for n in numbers) or "none"

    lines = [f"{s['done']} of {s['total']} steps checked" + (", passed on the fast track" if s["fast_track"] else ""),
             f"Risks: {listed(s['risks'])}", f"Waiting for information: {listed(s['waiting'])}",
             f"Doubts: {listed(s['doubts'])}",
             f"Not checked: {listed([n for n in s['open'] if n not in s['doubts']])}"]
    if comment:
        lines.append(f"Comment: {comment}")
    return "\n".join(lines)

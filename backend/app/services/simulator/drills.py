"""Short practice questions made from the KC: "what comes next?" and "what do you do when…?".

Questions are not stored. The id says which KC step, which kind and which seed, so the server can rebuild the same
question later and mark the answer. Options are put in a repeatable random order. Nothing here is graded or scored.
"""
from __future__ import annotations

import random

from app.services.kc import library as kclib

KINDS = ("next", "branch")


def _short(text: str, limit: int = 190) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def _branch_options(kc, step: dict) -> list[dict]:  # noqa: ANN001
    return [b for b in step.get("branches", []) if b.get("then")]


def eligible(kc, kind: str) -> list[int]:  # noqa: ANN001
    nums = kc.numbers()
    if kind == "next":
        return nums[:-1]
    return [s["step"] for s in kc.steps if _branch_options(kc, s)]


def make_id(kc_id: str, step: int, kind: str, seed: int) -> str:
    return f"{kc_id}:{step}:{kind}:{seed}"


def parse_id(qid: str) -> tuple[str, int, str, int]:
    try:
        kc_id, step, kind, seed = qid.rsplit(":", 3)
        if kind not in KINDS:
            raise ValueError
        return kc_id, int(step), kind, int(seed)
    except ValueError as e:
        raise KeyError("bad question id") from e


def build(qid: str) -> dict | None:
    """The full question, with the answer. Callers must strip it with `public` before sending it out."""
    kc_id, step_no, kind, seed = parse_id(qid)
    kc = kclib.get(kc_id)
    if kc is None or kc.placeholder or step_no not in eligible(kc, kind):
        return None
    rng = random.Random(f"{qid}")
    if kind == "next":
        nums = kc.numbers()
        nxt = nums[nums.index(step_no) + 1]
        correct = _short(kc.step_text(nxt))
        pool = [_short(kc.step_text(n)) for n in nums if n not in (step_no, nxt)]
        prompt = f"You have just finished Step {step_no}. What is the next step?"
        explanation = f"Step {nxt}: {kc.step_text(nxt)}"
        context = _short(kc.step_text(step_no), 260)
    else:
        step = kc.step(step_no)
        branches = _branch_options(kc, step)
        branch = rng.choice(branches)
        correct = _short(" ".join(t.strip() for t in branch["then"]))
        pool = [_short(" ".join(t.strip() for t in b["then"])) for s in kc.steps if s["step"] != step_no
                for b in _branch_options(kc, s)]
        pool += [_short(" ".join(t.strip() for t in b["then"])) for b in branches if b is not branch]
        prompt = f"At Step {step_no}: {branch['if'].strip()}. What do you do?"
        explanation = f"Step {step_no}: {kc.step_text(step_no)}"
        context = ""
    pool = [p for p in dict.fromkeys(pool) if p and p != correct]
    rng.shuffle(pool)
    options = pool[:3] + [correct]
    rng.shuffle(options)
    return {"id": qid, "kc_id": kc.kc_id, "step": step_no, "kind": kind, "prompt": prompt, "context": context,
            "options": options, "answer": options.index(correct), "explanation": explanation}


def public(q: dict) -> dict:
    return {k: q[k] for k in ("id", "kc_id", "step", "kind", "prompt", "context", "options")}


def pick(kc_id: str, weak_steps: list[int], count: int, rng: random.Random) -> list[dict]:
    """Questions about the steps this person missed, then others, until there are enough."""
    kc = kclib.get(kc_id)
    if kc is None:
        return []
    wanted: list[tuple[int, str]] = []
    for kind in KINDS:
        for n in eligible(kc, kind):
            wanted.append((n, kind))
    weak = [w for w in wanted if w[0] in weak_steps or (w[1] == "next" and w[0] + 1 in weak_steps)]
    rest = [w for w in wanted if w not in weak]
    rng.shuffle(weak)
    rng.shuffle(rest)
    out = []
    for n, kind in (weak + rest)[:count]:
        q = build(make_id(kc.kc_id, n, kind, rng.randrange(1_000_000)))
        if q:
            out.append(q)
    return out

"""Loads the simulator answer key (configuration/simulator/*.yaml) and builds ready-to-run scenarios.

A scenario is a list of checked items in order. Each item names the action the trainee must perform, the values
that must be entered, the KC steps it comes from, and its weight. Nothing here makes a business decision: it
only restates what the KC says, so that a trainee's actions can be compared with it.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from app.core.config import get_settings
from app.services.kc import library as kclib
from app.services.simulator import variants

_TEMPLATE = re.compile(r"\{\{\s*([A-Za-z0-9_.]+)\s*\}\}")


class SimConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Item:
    id: str
    action: str
    label: str
    kc: tuple[int, ...]
    weight: float
    critical: bool = False
    ends_session: bool = False
    expect: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Scenario:
    id: str
    process: str
    kc_id: str
    title: str
    difficulty: str
    description: str
    items: tuple[Item, ...]
    public: dict
    hidden: dict
    effects: dict
    scoring: dict
    assumptions: tuple[str, ...]
    target_minutes: int = 0
    story: dict | None = None

    def card(self) -> dict:
        card = {"id": self.id, "title": self.title, "difficulty": self.difficulty, "description": self.description,
                "process": self.process, "kc_id": self.kc_id, "target_minutes": self.target_minutes}
        if self.story:
            card["story"] = {"who": self.story["who"], "headline": self.story["headline"]}
        return card

    def story_public(self) -> dict | None:
        """What the trainee may see of the story before the result: who, the briefing, the case note. Never the scores."""
        if not self.story:
            return None
        s = self.story
        return {"who": s["who"], "headline": s["headline"], "briefing": list(s["briefing"]),
                "case_note": s.get("case_note", ""), "moments": len(s["moments"])}

    def moment_public(self, moment_id: str) -> dict | None:
        m = next((x for x in (self.story or {}).get("moments", []) if x["id"] == moment_id), None)
        if m is None:
            return None
        return {"id": m["id"], "speaker": m.get("speaker", ""), "prompt": m["prompt"],
                "choices": [{"id": c["id"], "text": c["text"]} for c in m["choices"]]}


def deep_merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def _lookup(root: dict, dotted: str):  # noqa: ANN202
    cur = root
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise SimConfigError(f"template {{{{{dotted}}}}} points at nothing")
        cur = cur[part]
    return cur


def resolve(value, root: dict):  # noqa: ANN001, ANN201
    """Fills {{public.x.y}} / {{hidden.x}} placeholders. A value that is only a placeholder keeps its type."""
    if isinstance(value, str):
        whole = _TEMPLATE.fullmatch(value.strip())
        if whole:
            return _lookup(root, whole.group(1))
        return _TEMPLATE.sub(lambda m: str(_lookup(root, m.group(1))), value)
    if isinstance(value, dict):
        return {k: resolve(v, root) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve(v, root) for v in value]
    return value


STORY_ASSUMPTION = ("The people, the moments and the wording of what to say to a member in this story are written by the "
                    "product team to build empathy. They are not part of the KC. The client's training and quality team "
                    "should review them before use.")
MAX_CARE = 2


def _story(sc: dict, item_ids: list[str]) -> dict | None:
    """Checks the optional story block of a scenario. The care scores stay on the server."""
    story = sc.get("story")
    if not story:
        return None
    for key in ("who", "headline", "briefing", "purpose", "moments"):
        if not story.get(key):
            raise SimConfigError(f"scenario {sc['id']}: story needs {key}")
    seen: set[str] = set()
    for m in story["moments"]:
        if m["id"] in seen:
            raise SimConfigError(f"scenario {sc['id']}: duplicate moment {m['id']}")
        seen.add(m["id"])
        if m.get("after") not in item_ids[:-1]:
            raise SimConfigError(f"scenario {sc['id']}: moment {m['id']} must come after a step that is not the last")
        choices = m.get("choices") or []
        cids = [c["id"] for c in choices]
        if len(choices) < 3 or len(set(cids)) != len(cids):
            raise SimConfigError(f"scenario {sc['id']}: moment {m['id']} needs at least 3 choices with unique ids")
        if any(c.get("care") not in range(MAX_CARE + 1) or not c.get("why") for c in choices):
            raise SimConfigError(f"scenario {sc['id']}: every choice needs care 0-{MAX_CARE} and a why")
        if not any(c["care"] == MAX_CARE for c in choices):
            raise SimConfigError(f"scenario {sc['id']}: moment {m['id']} has no best answer")
    return story


def build_one(raw: dict, sc: dict, seed: int = 0) -> Scenario:
    """One scenario from the answer key. Seed 0 keeps the data as written; any other seed gives this attempt its own."""
    segments = raw["segments"]
    scoring = raw.get("scoring", {})
    data = variants.apply(deep_merge(raw["base"], sc.get("overrides") or {}), seed, keep_member=bool(sc.get("story")))
    public, hidden = data.get("public", {}), data.get("hidden", {})
    root = {"public": public, "hidden": hidden}
    items: list[Item] = []
    for seg_name in sc["path"]:
        if seg_name not in segments:
            raise SimConfigError(f"scenario {sc['id']}: unknown segment {seg_name!r}")
        for it in segments[seg_name]:
            items.append(Item(
                id=it["id"], action=it["action"], label=it["label"], kc=tuple(it.get("kc", [])),
                weight=float(it["weight"]), critical=bool(it.get("critical", False)),
                ends_session=bool(it.get("ends_session", False)), expect=resolve(it.get("expect") or {}, root)))
    ids = [i.id for i in items]
    actions = [i.action for i in items]
    if len(set(ids)) != len(ids) or len(set(actions)) != len(actions):
        raise SimConfigError(f"scenario {sc['id']}: item ids and actions must each be unique")
    if not items[-1].ends_session:
        raise SimConfigError(f"scenario {sc['id']}: the last item must end the session")
    story = _story(sc, ids)
    return Scenario(
        id=sc["id"], process=raw["process"], kc_id=raw["kc_id"], title=sc["title"],
        difficulty=sc.get("difficulty", "Basic"), description=sc.get("description", ""), items=tuple(items),
        public=public, hidden=hidden, effects=resolve(sc.get("effects") or {}, root), scoring=scoring,
        assumptions=tuple(raw.get("assumptions", [])) + (STORY_ASSUMPTION,) if story else tuple(raw.get("assumptions", [])),
        target_minutes=int(sc.get("target_minutes", 0)), story=story)


def build(raw: dict) -> dict[str, Scenario]:
    return {sc["id"]: build_one(raw, sc) for sc in raw["scenarios"]}


def validate_against_kc(scenarios: dict[str, Scenario], kc) -> list[str]:  # noqa: ANN001
    """Problems between the answer key and the KC: unknown step numbers, or KC steps no scenario checks."""
    problems: list[str] = []
    known = set(kc.numbers())
    used: set[int] = set()
    for s in scenarios.values():
        for it in s.items:
            for n in it.kc:
                if n not in known:
                    problems.append(f"{s.id}/{it.id}: KC {kc.kc_id} has no step {n}")
                used.add(n)
    for n in sorted(known - used):
        problems.append(f"KC step {n} is not checked by any scenario")
    return problems


def load_file(path: Path) -> dict[str, Scenario]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return build(raw)


@lru_cache
def _raws(directory: str) -> dict[str, tuple[dict, dict]]:
    """scenario id -> (the answer-key file it came from, its own entry)."""
    found: dict[str, tuple[dict, dict]] = {}
    for p in sorted(Path(directory).glob("*.yaml")):
        raw = yaml.safe_load(p.read_text(encoding="utf-8"))
        for sc in raw["scenarios"]:
            if sc["id"] in found:
                raise SimConfigError(f"duplicate scenario id {sc['id']}")
            found[sc["id"]] = (raw, sc)
    return found


@lru_cache
def _all(directory: str) -> dict[str, Scenario]:
    scenarios = {sid: build_one(raw, sc) for sid, (raw, sc) in _raws(directory).items()}
    for sc in scenarios.values():
        kc = kclib.get(sc.kc_id)
        if kc is None:
            raise SimConfigError(f"scenario {sc.id} refers to unknown KC {sc.kc_id}")
    return scenarios


def scenarios() -> dict[str, Scenario]:
    """The scenarios with their standard data (seed 0). Used for validation and the list of cases."""
    return _all(str(get_settings().configuration_dir / "simulator"))


@lru_cache(maxsize=512)
def _variant(directory: str, scenario_id: str, seed: int) -> Scenario:
    raw, sc = _raws(directory)[scenario_id]
    return build_one(raw, sc, seed)


def scenario_for(scenario_id: str, seed: int) -> Scenario | None:
    """The scenario as one attempt sees it: same steps and scoring, that attempt's own names and numbers."""
    directory = str(get_settings().configuration_dir / "simulator")
    if scenario_id not in _raws(directory):
        return None
    return _variant(directory, scenario_id, int(seed or 0))


def reload() -> None:
    _all.cache_clear()
    _raws.cache_clear()
    _variant.cache_clear()


def check() -> None:
    """Startup check: every scenario must agree with its KC. A mismatch stops the application with a clear message."""
    problems: list[str] = []
    by_kc: dict[str, dict[str, Scenario]] = {}
    for sc in scenarios().values():
        by_kc.setdefault(sc.kc_id, {})[sc.id] = sc
    for kc_id, group in by_kc.items():
        problems += validate_against_kc(group, kclib.get(kc_id))
    if problems:
        raise SimConfigError("Simulator and KC disagree: " + "; ".join(problems))

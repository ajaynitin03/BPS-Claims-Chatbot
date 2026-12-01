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

    def card(self) -> dict:
        return {"id": self.id, "title": self.title, "difficulty": self.difficulty, "description": self.description,
                "process": self.process, "kc_id": self.kc_id}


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


def build(raw: dict) -> dict[str, Scenario]:
    segments = raw["segments"]
    scoring = raw.get("scoring", {})
    out: dict[str, Scenario] = {}
    for sc in raw["scenarios"]:
        data = deep_merge(raw["base"], sc.get("overrides") or {})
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
        out[sc["id"]] = Scenario(
            id=sc["id"], process=raw["process"], kc_id=raw["kc_id"], title=sc["title"],
            difficulty=sc.get("difficulty", "Basic"), description=sc.get("description", ""), items=tuple(items),
            public=public, hidden=hidden, effects=resolve(sc.get("effects") or {}, root), scoring=scoring,
            assumptions=tuple(raw.get("assumptions", [])))
    return out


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
def _all(directory: str) -> dict[str, Scenario]:
    scenarios: dict[str, Scenario] = {}
    for p in sorted(Path(directory).glob("*.yaml")):
        for sid, sc in load_file(p).items():
            if sid in scenarios:
                raise SimConfigError(f"duplicate scenario id {sid}")
            scenarios[sid] = sc
    for sc in scenarios.values():
        kc = kclib.get(sc.kc_id)
        if kc is None:
            raise SimConfigError(f"scenario {sc.id} refers to unknown KC {sc.kc_id}")
    return scenarios


def scenarios() -> dict[str, Scenario]:
    return _all(str(get_settings().configuration_dir / "simulator"))


def reload() -> None:
    _all.cache_clear()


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

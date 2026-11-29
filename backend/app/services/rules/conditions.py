"""Safe, declarative condition language for scenario rules.

No eval(), no expressions, no attribute access: a closed set of operators over dotted fact paths.

    {all: [cond, ...]} | {any: [cond, ...]} | {not: cond}
    {fact: "derived.missing_documents", op: "empty"}
    {fact: "exposure.vehicle_value", op: "lte", value: 60000}
    {fact: "a.b", op: "eq", value_fact: "c.d"}         # compare two facts
"""
from __future__ import annotations

from typing import Any

COMPARISON_OPS = {"eq", "ne", "gt", "gte", "lt", "lte", "in", "not_in", "contains"}
UNARY_OPS = {"exists", "missing", "is_true", "is_false", "empty", "not_empty"}
ALL_OPS = COMPARISON_OPS | UNARY_OPS
_MISSING = object()


class ConditionError(ValueError):
    pass


def validate_condition(cond: Any, where: str = "condition") -> None:
    """Raise ConditionError on any malformed condition. Called at config load time."""
    if not isinstance(cond, dict) or not cond:
        raise ConditionError(f"{where}: condition must be a non-empty mapping")
    keys = set(cond)
    if keys == {"all"} or keys == {"any"}:
        items = cond[next(iter(keys))]
        if not isinstance(items, list) or not items:
            raise ConditionError(f"{where}: '{next(iter(keys))}' needs a non-empty list")
        for i, c in enumerate(items):
            validate_condition(c, f"{where}.{next(iter(keys))}[{i}]")
        return
    if keys == {"not"}:
        validate_condition(cond["not"], f"{where}.not")
        return
    if "fact" not in cond or "op" not in cond:
        raise ConditionError(f"{where}: leaf needs 'fact' and 'op' (got keys {sorted(keys)})")
    allowed = {"fact", "op", "value", "value_fact"}
    if keys - allowed:
        raise ConditionError(f"{where}: unknown keys {sorted(keys - allowed)}")
    path, op = cond["fact"], cond["op"]
    if not isinstance(path, str) or not all(part.isidentifier() for part in path.split(".")):
        raise ConditionError(f"{where}: invalid fact path {path!r}")
    if op not in ALL_OPS:
        raise ConditionError(f"{where}: unknown operator {op!r}; allowed: {sorted(ALL_OPS)}")
    if op in COMPARISON_OPS:
        if ("value" in cond) == ("value_fact" in cond):
            raise ConditionError(f"{where}: operator {op!r} needs exactly one of 'value' or 'value_fact'")
        if op in {"in", "not_in"} and "value" in cond and not isinstance(cond["value"], list):
            raise ConditionError(f"{where}: operator {op!r} needs a list value")
    elif "value" in cond or "value_fact" in cond:
        raise ConditionError(f"{where}: operator {op!r} takes no value")


def resolve(facts: dict, path: str) -> Any:
    cur: Any = facts
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return _MISSING
    return cur


def _is_empty(v: Any) -> bool:
    return v is _MISSING or v is None or v == "" or (isinstance(v, (list, dict, tuple, set)) and len(v) == 0)


def evaluate(cond: dict, facts: dict, trace: dict[str, Any] | None = None) -> bool:
    """Evaluate a validated condition. `trace` collects every fact value consulted (for explainability)."""
    if "all" in cond:
        return all(evaluate(c, facts, trace) for c in cond["all"])
    if "any" in cond:
        return any(evaluate(c, facts, trace) for c in cond["any"])
    if "not" in cond:
        return not evaluate(cond["not"], facts, trace)

    path, op = cond["fact"], cond["op"]
    actual = resolve(facts, path)
    if trace is not None:
        trace[path] = None if actual is _MISSING else actual

    if op == "exists":
        return actual is not _MISSING and actual is not None
    if op == "missing":
        return actual is _MISSING or actual is None
    if op == "empty":
        return _is_empty(actual)
    if op == "not_empty":
        return not _is_empty(actual)
    if op == "is_true":
        return actual is True
    if op == "is_false":
        return actual is False

    if "value_fact" in cond:
        expected = resolve(facts, cond["value_fact"])
        if trace is not None:
            trace[cond["value_fact"]] = None if expected is _MISSING else expected
        if expected is _MISSING:
            return False
    else:
        expected = cond["value"]
    if actual is _MISSING or actual is None:
        return False  # unknown facts never satisfy a comparison (insufficient evidence != adverse)
    try:
        if op == "eq":
            return actual == expected
        if op == "ne":
            return actual != expected
        if op == "gt":
            return actual > expected
        if op == "gte":
            return actual >= expected
        if op == "lt":
            return actual < expected
        if op == "lte":
            return actual <= expected
        if op == "in":
            return actual in expected
        if op == "not_in":
            return actual not in expected
        if op == "contains":
            return expected in actual
    except TypeError:
        return False
    raise ConditionError(f"unhandled operator {op}")  # pragma: no cover

"""Loads and validates all configuration files once; fails fast on any invalid file."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from pydantic import ValidationError

from app.core.config import get_settings
from app.services.rules.config_schema import (
    ClaimsConfig, ProductConfig, WorkflowConfig, canonical_hash, load_yaml,
)


class ConfigurationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Registry:
    workflow: WorkflowConfig
    workflow_raw: dict
    workflow_hash: str
    products: dict[str, ProductConfig]
    claims: ClaimsConfig


_lock = Lock()
_registry: Registry | None = None


def _validate(model, path: Path):  # noqa: ANN001
    try:
        raw = load_yaml(path)
        if isinstance(raw, dict):  # top-level keys starting with "_" hold YAML anchors only
            raw = {k: v for k, v in raw.items() if not str(k).startswith("_")}
        return model.model_validate(raw)
    except ValidationError as e:
        raise ConfigurationError(f"Invalid configuration file {path.name}:\n{e}") from e
    except Exception as e:  # yaml errors etc.
        raise ConfigurationError(f"Cannot read configuration file {path.name}: {e}") from e


def load_registry(config_dir: Path | None = None) -> Registry:
    config_dir = config_dir or get_settings().configuration_dir
    wf_path = config_dir / "scenarios" / "underwriting_workflow.yaml"
    workflow = _validate(WorkflowConfig, wf_path)
    products: dict[str, ProductConfig] = {}
    for p in sorted((config_dir / "products").glob("*.yaml")):
        pc = _validate(ProductConfig, p)
        products[pc.product_line] = pc
    missing = {pl for s in workflow.scenarios for pl in s.applies_to} - set(products)
    if missing:
        raise ConfigurationError(f"Scenarios reference product lines without configuration: {sorted(missing)}")
    claims = _validate(ClaimsConfig, config_dir / "claims" / "requirements.yaml")
    raw = workflow.model_dump(mode="json")
    # The hash covers the workflow AND the product configs it depends on, so any rule change is a new version.
    snapshot = {"workflow": raw, "products": {k: v.model_dump(mode="json") for k, v in products.items()}}
    return Registry(workflow=workflow, workflow_raw=snapshot, workflow_hash=canonical_hash(snapshot),
                    products=products, claims=claims)


def get_registry() -> Registry:
    global _registry
    with _lock:
        if _registry is None:
            _registry = load_registry()
        return _registry


def reload_registry() -> Registry:
    global _registry
    with _lock:
        _registry = load_registry()
        return _registry

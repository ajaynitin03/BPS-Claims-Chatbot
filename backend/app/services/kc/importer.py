"""Adding or updating a KC from the browser: check it, convert Word, save it, keep the old version, show what changed.

A KC is only saved when it is valid and the simulator's answer key still agrees with it, because an article that
disagrees with the answer key would stop the application from starting.
"""
from __future__ import annotations

import io
import re
from datetime import date
from pathlib import Path

import yaml

from app.core.config import get_settings
from app.services.kc import library as kclib
from app.services.knowledge import ingest
from app.services.simulator import config as sim_config

MAX_BYTES = 400_000
_SLUG = re.compile(r"[^A-Za-z0-9._-]+")


def _versions_dir() -> Path:
    d = get_settings().data_dir / "kc_versions"  # outside knowledge_base, so old versions are never served
    d.mkdir(parents=True, exist_ok=True)
    return d


def _kind(filename: str, content: str) -> str:
    name = filename.lower()
    if name.endswith((".yaml", ".yml")):
        return "yaml"
    if name.endswith(".md"):
        return "md"
    return "yaml" if re.match(r"^\s*kc_id\s*:", content) else "md"


def check(filename: str, content: str) -> dict:
    """Everything a supervisor needs to see before saving. Never writes anything."""
    errors: list[str] = []
    warnings: list[str] = []
    info: dict = {}
    kind = _kind(filename, content)
    if len(content.encode()) > MAX_BYTES:
        errors.append("The file is too large for a KC article.")
    elif not content.strip():
        errors.append("The file is empty.")
    elif kind == "yaml":
        _check_yaml(content, errors, warnings, info)
    else:
        _check_markdown(content, errors, warnings, info)
    existing = kclib.get(info.get("kc_id", "")) if kind == "yaml" else None
    info.update(kind=kind, replaces=bool(existing), current_version=existing.version if existing else None)
    if existing and info.get("version") == existing.version:
        errors.append(f"{existing.kc_id} version {existing.version} already exists. Raise the version number to replace it.")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "info": info}


def _check_yaml(content: str, errors: list[str], warnings: list[str], info: dict) -> None:
    try:
        kc = kclib.parse_kc(content, "upload")
    except yaml.YAMLError as e:
        errors.append(f"This is not valid YAML: {str(e).splitlines()[0]}")
        return
    except Exception as e:  # noqa: BLE001
        errors.append(str(e))
        return
    numbers = kc.numbers()
    gaps = [n for n in range(numbers[0], numbers[-1] + 1) if n not in numbers]
    if gaps:
        warnings.append("Step " + ", ".join(map(str, gaps)) + " is missing. Check the source before approving.")
    for s in kc.steps:
        for b in s.get("branches", []):
            target = b.get("continue_to")
            if target and target not in numbers:
                errors.append(f"Step {s['step']} says continue to Step {target}, which does not exist.")
        if re.search(r"(?i)\b(todo|tbd|lorem ipsum)\b", kclib.render_step(s)):
            warnings.append(f"Step {s['step']} still has placeholder text.")
    if kc.status != "approved":
        warnings.append(f"Status is '{kc.status}'. The assistant only answers from approved articles.")
    if kc.placeholder:
        warnings.append("This article is marked as a placeholder, so the assistant will not use it.")
    uses = {s.id: s for s in sim_config.scenarios().values() if s.kc_id == kc.kc_id}
    if uses:
        problems = sim_config.validate_against_kc(uses, kc)
        errors += [f"The simulator answer key must be updated first: {p}" for p in problems]
    info.update(kc_id=kc.kc_id, title=kc.title, version=kc.version, status=kc.status, steps=len(kc.steps),
                screens=len(kc.screens), used_by_simulator=sorted(uses))


def _check_markdown(content: str, errors: list[str], warnings: list[str], info: dict) -> None:
    try:
        meta, body = ingest.split_frontmatter(content)
        date.fromisoformat(str(meta["effective_date"]))
    except Exception as e:  # noqa: BLE001
        errors.append(f"Markdown articles need a frontmatter block with doc_id, title, product_line, doc_type, "
                      f"source_type, version, effective_date, status and synthetic. {e}")
        return
    chunks = ingest.chunk_markdown(body)
    if not chunks:
        errors.append("There are no ## or ### sections with text. The assistant answers from those sections.")
    if str(meta["doc_id"]) in kclib.library():
        errors.append(f"{meta['doc_id']} is already a structured KC. Use a different doc_id.")
    if str(meta["status"]) != "approved":
        warnings.append(f"Status is '{meta['status']}'. The assistant only answers from approved articles.")
    if not any(re.search(r"(?i)\bstep\s*\d", c.heading_path + " " + c.text) for c in chunks):
        warnings.append("No section mentions a step number, so answers about a numbered step will not find it.")
    info.update(kc_id=str(meta["doc_id"]), title=str(meta["title"]), version=str(meta["version"]),
                status=str(meta["status"]), steps=len(chunks), screens=0, used_by_simulator=[])


def save(db, filename: str, content: str) -> dict:  # noqa: ANN001
    report = check(filename, content)
    if not report["ok"]:
        return report
    info = report["info"]
    folder = get_settings().knowledge_dir / ("kc" if info["kind"] == "yaml" else "imported")
    folder.mkdir(parents=True, exist_ok=True)
    slug = _SLUG.sub("_", info["kc_id"]).strip("._").lower() or "article"
    path = folder / (f"{slug}.kc.yaml" if info["kind"] == "yaml" else f"{slug}.md")
    if info["kind"] == "yaml":
        old = kclib.get(info["kc_id"])
        if old is not None:
            old_path = get_settings().knowledge_dir / old.path if old.path else None
            target = old_path if old_path and old_path.is_file() else path
            archive = _versions_dir() / f"{old.kc_id}__v{old.version}.kc.yaml"
            archive.write_text(target.read_text(encoding="utf-8"), encoding="utf-8")
            path = target
    path.write_text(content if content.endswith("\n") else content + "\n", encoding="utf-8")
    kclib.reload_library()
    sim_config.reload()
    settings = get_settings()
    report["reindexed"] = ingest.ingest(db, settings.knowledge_dir, settings.index_path)
    db.commit()
    report["saved_as"] = path.relative_to(settings.knowledge_dir).as_posix()
    return report


# ---- Word -> a Markdown draft ---------------------------------------------------------------------------

def docx_to_markdown(data: bytes) -> str:
    """A draft only. Headings become ## sections, numbered lines stay numbered. The supervisor completes the frontmatter."""
    from docx import Document

    doc = Document(io.BytesIO(data))
    lines: list[str] = []
    title = ""
    for p in doc.paragraphs:
        text = p.text.strip()
        if not text:
            continue
        style = (p.style.name or "").lower() if p.style is not None else ""
        if style == "title" or (style == "heading 1" and not title):
            title = title or text
            continue
        if style.startswith("heading"):
            lines.append(f"\n## {text}\n")
        elif "list" in style:
            lines.append(f"- {text}")
        else:
            lines.append(text + "\n")
    for t in doc.tables:
        for row in t.rows:
            lines.append("| " + " | ".join(c.text.strip().replace("\n", " ") for c in row.cells) + " |")
        lines.append("")
    front = ("---\ndoc_id: KC-NEW-001\n"
             f"title: {title or 'Untitled article'}\nproduct_line: homeowners\ndoc_type: kc\nsource_type: kc\n"
             f"version: \"1.0\"\neffective_date: {date.today().isoformat()}\nstatus: draft\nsynthetic: true\n---\n\n")
    return front + "\n".join(lines).strip() + "\n"


# ---- versions ---------------------------------------------------------------------------------------------

def versions(kc_id: str) -> list[str]:
    """Versions that can be compared: the live one and every archived one, oldest first."""
    found = {p.name.split("__v", 1)[1].removesuffix(".kc.yaml") for p in _versions_dir().glob(f"{kc_id}__v*.kc.yaml")}
    live = kclib.get(kc_id)
    if live:
        found.add(live.version)
    return sorted(found, key=lambda v: [int(x) if x.isdigit() else x for x in re.split(r"[.\-]", v)])


def _load(kc_id: str, version: str):  # noqa: ANN202
    live = kclib.get(kc_id)
    if live and live.version == version:
        return live
    p = _versions_dir() / f"{kc_id}__v{version}.kc.yaml"
    return kclib.parse_kc(p.read_text(encoding="utf-8"), p.name) if p.is_file() else None


def diff(kc_id: str, a: str, b: str) -> dict | None:
    """Step-by-step changes from version a to version b."""
    old, new = _load(kc_id, a), _load(kc_id, b)
    if old is None or new is None:
        return None
    changes = []
    for n in sorted(set(old.numbers()) | set(new.numbers())):
        before, after = old.step_text(n), new.step_text(n)
        if not before:
            changes.append({"step": n, "change": "added", "before": "", "after": after})
        elif not after:
            changes.append({"step": n, "change": "removed", "before": before, "after": ""})
        elif before != after:
            changes.append({"step": n, "change": "changed", "before": before, "after": after})
    meta = [{"field": f, "before": str(getattr(old, f)), "after": str(getattr(new, f))}
            for f in ("title", "status", "effective_date", "summary") if str(getattr(old, f)) != str(getattr(new, f))]
    return {"kc_id": kc_id, "from": a, "to": b, "steps": changes, "details": meta,
            "unchanged": len(set(old.numbers()) & set(new.numbers())) - sum(1 for c in changes if c["change"] == "changed")}

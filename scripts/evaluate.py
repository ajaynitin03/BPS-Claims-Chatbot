"""Evaluation over the synthetic gold sets (local retrieval and deterministic components only; no API calls).

Run from the project root:  backend\\.venv\\Scripts\\python.exe scripts\\evaluate.py
Writes docs/EVALUATION_REPORT.md. Results describe synthetic data only and say nothing about production accuracy.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import app  # noqa: E402,F401  (limits maths threads before numpy loads)
os.environ.update({"DATA_DIR": tempfile.mkdtemp(prefix="ussa-eval-"), "AI_PROVIDER": "mock", "DATABASE_URL": ""})

import yaml  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.session import SessionLocal, create_all  # noqa: E402
from app.services.documents.parser import parse_document  # noqa: E402
from app.services.knowledge import vectors  # noqa: E402
from app.services.knowledge.ingest import ingest  # noqa: E402
from app.services.knowledge.retriever import FTSRetriever  # noqa: E402
from app.services.rules.engine import run_workflow  # noqa: E402
from app.services.rules.facts import derive_facts  # noqa: E402
from app.services.rules.registry import load_registry  # noqa: E402
from app.services.synthetic.adapters import to_fact_inputs  # noqa: E402
from app.services.synthetic.generator import generate_applications  # noqa: E402


def main() -> None:
    settings = get_settings()
    gold = yaml.safe_load((ROOT / "synthetic_data" / "expected_results" / "qa_gold.yaml").read_text(encoding="utf-8"))
    registry = load_registry()
    apps = generate_applications(settings.synthetic_seed)

    # workflow correctness
    correct = 0
    for a in apps:
        facts = derive_facts(to_fact_inputs(a, apps, registry), registry.products[a.product_line])
        correct += run_workflow(registry.workflow, facts, a.product_line).final_status == a.expected_final_status

    # extraction accuracy: every labelled line the generator wrote must be recovered exactly
    total = hit = 0
    for a in apps:
        if a.archetype == "illegible_document":
            continue
        for d in a.documents:
            parsed = parse_document(d.filename, d.text.encode(), 10_000_000).fields
            for line in d.text.splitlines():
                if ": " in line and not line.startswith(">") and line.split(": ")[0].istitle():
                    label, value = line.split(": ", 1)
                    total += 1
                    hit += parsed.get(label.lower().replace(" ", "_").replace("'", "_")) == value.strip()

    # retrieval and unsupported-question behaviour, lexical and (if the model is downloaded) hybrid
    heldout = yaml.safe_load((ROOT / "synthetic_data" / "expected_results" / "qa_heldout.yaml").read_text(encoding="utf-8"))
    fresh = yaml.safe_load((ROOT / "synthetic_data" / "expected_results" / "qa_fresh.yaml").read_text(encoding="utf-8"))
    create_all()
    columns: dict[str, dict] = {}
    notes: list[str] = []
    modes = ["lexical"]
    if (ROOT / "data" / "models").exists():
        modes.append("hybrid")
    with SessionLocal() as db:
        for mode in modes:
            if mode == "hybrid":
                shutil.copytree(ROOT / "data" / "models", settings.model_dir, dirs_exist_ok=True)
                vectors.get_embedder.cache_clear()
            built = ingest(db, settings.knowledge_dir, settings.index_path)["vector_search"]
            if mode == "hybrid" and not built:
                notes.append("Hybrid retrieval could not be built on this machine.")
                break
            r = FTSRetriever(settings.index_path)
            for set_name, data, gate in [(n, d, g) for g in ("strict", "broad")
                                          for n, d in (("dev", gold), ("held-out", heldout), ("everyday", fresh))]:
                hits5 = hits1 = 0
                for g in data["answerable"]:
                    results = r.search(db, g["question"], top_k=5, gate=gate)
                    ok = any(g["expect_text"].lower() in x.text.lower() for x in results)
                    hits5 += ok
                    hits1 += bool(results) and g["expect_text"].lower() in results[0].text.lower()
                    if not ok:
                        notes.append(f"{mode}/{set_name}/{gate} retrieval miss: {g['question']}")
                col = {"Expected passage in top 5": f"{hits5}/{len(data['answerable'])}",
                       "Expected passage ranked first": f"{hits1}/{len(data['answerable'])}"}
                for key, title in (("out_of_domain", "Off-topic questions refused"),
                                   ("in_domain_unanswerable", "Unanswerable insurance questions refused")):
                    if key in data:
                        answered = [q for q in data[key] if r.search(db, q, gate=gate)]
                        col[title] = f"{len(data[key]) - len(answered)}/{len(data[key])}"
                        notes += [f"{mode}/{set_name}/{gate} not refused: {q}" for q in answered]
                    else:
                        col[title] = "-"
                columns[f"{mode}, {set_name} | {gate}"] = col

    rows = ["Expected passage in top 5", "Expected passage ranked first", "Off-topic questions refused",
            "Unanswerable insurance questions refused"]
    lines = [
        "# Evaluation report (synthetic data only)", "",
        f"Generated {date.today().isoformat()} by `scripts/evaluate.py`. Local components only; **Gemini output quality was not evaluated**.",
        "These figures measure the prototype against its own synthetic data and **do not indicate production accuracy**.", "",
        "## Workflow and extraction", "", "| Measure | Result |", "|---|---|",
        f"| Workflow final status matches expected | {correct}/{len(apps)} |",
        f"| Labelled-field extraction (synthetic text templates) | {hit}/{total} |", "",
        "## Retrieval", "",
        "`dev` questions were used to calibrate the relevance gate. `held-out` questions were written before the gate "
        "was changed. `everyday` questions use casual wording and were written before the phase 3 search changes. Neither is "
        "used for tuning, but all three sets were written by the same author as the system, so treat them as indicative.", "",
        "The synonym list was written after the `everyday` questions and shares words with them. Re-measured on 2026-11-29 with "
        "synonyms switched off, hybrid search with the broad check still found 12/12 in the top 5 (7/12 first); the strict "
        "check fell to 1/12. The broad check is expected to let unanswerable insurance questions through: the model reads "
        "the passages and has to say they do not answer.", "",
    ]
    for gate, title in (("strict", "Strict check (offline answers, which quote passages directly)"),
                        ("broad", "Broad check (with Gemini, which reads the passages and can say they do not answer)")):
        chosen = {k.split(" | ")[0]: c for k, c in columns.items() if k.endswith(f" | {gate}")}
        lines += [f"### {title}", "", "| Measure | " + " | ".join(chosen) + " |", "|---|" + "---|" * len(chosen)]
        lines += [f"| {row} | " + " | ".join(c[row] for c in chosen.values()) + " |" for row in rows]
        lines += [""]
    lines += ["", "The sets are small, so one question moves a figure by 10 to 20 points.", ""]
    if notes:
        lines += ["## Failures in this run", ""] + [f"- {n}" for n in notes] + [""]
    (ROOT / "docs" / "EVALUATION_REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()

"""Automated audit lint. Findings are candidates; they do not rewrite the paper."""
from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

from project_lib import ROOT, load_json, write_json_atomic
from registry_lib import csv_records, records


PLACEHOLDER = re.compile(r"\b(TODO|FIXME|TBD|PLACEHOLDER)\b|占位|待补充", re.I)


def lint(root: Path) -> list[dict]:
    findings: list[dict] = []

    def add(check_id: str, ok: bool, message: str, route_to: str) -> None:
        if not ok:
            findings.append({"check_id": check_id, "message": message, "route_to": route_to})

    for rel in ("experiments/registry.json", "paper/claim_registry.csv", "paper/figure_registry.csv", "paper/figures.json", "review/scorecard.json"):
        path = root / rel
        add(f"exists.{rel}", path.exists() or rel.endswith(".json"), f"{rel} missing", "cumcm-orchestrator")

    for exp in records(root, "experiments/registry.json"):
        exp_id = exp.get("experiment_id", "UNKNOWN")
        add(f"seed.{exp_id}", exp.get("random_seed") not in (None, ""), f"{exp_id}: missing random seed", "cumcm-data-experiment")
        add(f"env.{exp_id}", bool(exp.get("environment")), f"{exp_id}: missing environment", "cumcm-data-experiment")
        add(f"hash.{exp_id}", bool(exp.get("input_hashes")), f"{exp_id}: missing input hashes", "cumcm-data-experiment")
        for rel in exp.get("result_files", []):
            add(f"result.{exp_id}.{rel}", (root / rel).is_file() or exp.get("status") != "succeeded", f"{exp_id}: missing result {rel}", "cumcm-data-experiment")
        if exp.get("status") == "succeeded" and not exp.get("result_files"):
            add(f"empty.{exp_id}", False, f"{exp_id}: succeeded without result files", "cumcm-data-experiment")

    for row in csv_records(root, "paper/claim_registry.csv"):
        claim_id = row.get("claim_id", "UNKNOWN")
        if row.get("status") == "supported":
            evidence = [part.strip() for part in (row.get("evidence_files") or "").split(";") if part.strip()]
            add(f"claim.{claim_id}", bool(evidence), f"{claim_id}: supported without evidence", "cumcm-paper-architect")
            for rel in evidence:
                add(f"claim.file.{claim_id}.{rel}", (root / rel).is_file(), f"{claim_id}: missing evidence {rel}", "cumcm-paper-architect")

    for row in csv_records(root, "paper/figure_registry.csv"):
        if row.get("status") not in {"final", "used"}:
            continue
        fig_id = row.get("figure_id", "UNKNOWN")
        for column in ("source_script", "source_data"):
            rel = (row.get(column) or "").strip()
            add(f"figure.{fig_id}.{column}", bool(rel) and (root / rel).is_file(), f"{fig_id}: missing {column}", "cumcm-visualization")

    for path in (root / "paper").rglob("*"):
        if path.suffix.lower() not in {".md", ".tex", ".txt"}:
            continue
        text = path.read_text(encoding="utf-8")
        if PLACEHOLDER.search(text):
            add(f"placeholder.{path.name}", False, f"{path.name}: unresolved placeholder", "cumcm-paper-architect")

    issues = load_json(root / "audit" / "issues.json", []) or []
    if not isinstance(issues, list):
        add("issues.schema", False, "audit/issues.json must be an array", "cumcm-audit-debug")
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    root = args.root.resolve()
    findings = lint(root)
    write_json_atomic(root / "audit" / "audit_lint.json", findings)
    print(json.dumps(findings, ensure_ascii=False, indent=2))
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Repository integrity checks. Empty INIT registries are allowed."""
from __future__ import annotations

import argparse
import ast
import json
import re
from pathlib import Path

from project_lib import ROOT, load_json, read_jsonl
from registry_lib import csv_records, index, records
from update_state import canonicalize

SKILLS = [
    "cumcm-problem-framing", "cumcm-knowledge-retrieval", "cumcm-model-design",
    "cumcm-data-experiment", "cumcm-visualization", "cumcm-paper-architect",
    "cumcm-reviewer", "cumcm-audit-debug", "cumcm-ai-disclosure",
    "cumcm-orchestrator", "cumcm-retrospective",
]
SCHEMA_NAMES = (
    "source", "theory_card", "paper_pattern", "reviewer_case", "mistake",
    "experiment", "figure", "artifact", "decision", "human_review",
    "ai_interaction", "review_finding", "rule_snapshot", "stage_gate",
    "task", "data_contract",
)
LINK = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def unique_ids(items: list[dict], key: str, label: str) -> list[str]:
    errors = []
    seen: set[str] = set()
    for item in items:
        value = item.get(key)
        if not value:
            errors.append(f"{label}: missing {key}")
        elif value in seen:
            errors.append(f"{label}: duplicate {key} {value}")
        else:
            seen.add(value)
    return errors


def markdown_links(path: Path) -> list[str]:
    errors = []
    text = path.read_text(encoding="utf-8")
    for target in LINK.findall(text):
        href = target.split()[0].strip("<>")
        if href.startswith(("http://", "https://", "mailto:", "#")):
            continue
        href = href.split("#", 1)[0]
        if not href:
            continue
        resolved = (path.parent / href).resolve()
        if not resolved.exists():
            errors.append(f"{path.as_posix()}: broken link {href}")
    return errors


def check(root: Path) -> list[str]:
    errors: list[str] = []
    for name in SKILLS:
        path = root / ".agents" / "skills" / name / "SKILL.md"
        if not path.is_file():
            errors.append(f"missing skill: {name}")
            continue
        text = path.read_text(encoding="utf-8")
        if not text.startswith("---") or f"name: {name}" not in text.split("---", 2)[1]:
            errors.append(f"invalid skill metadata: {name}")
        errors.extend(markdown_links(path))
        for ref in (path.parent / "references").rglob("*.md"):
            errors.extend(markdown_links(ref))

    for name in SCHEMA_NAMES:
        path = root / "schemas" / f"{name}.schema.json"
        try:
            schema = json.loads(path.read_text(encoding="utf-8"))
            ast.literal_eval(repr(schema))
            if schema.get("type") != "object":
                errors.append(f"{path.name}: schema type must be object")
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            errors.append(f"schema parse failed {path.name}: {exc}")

    for rel, key in (
        ("knowledge/sources/source_registry.json", "source_id"),
        ("experiments/registry.json", "experiment_id"),
        ("logs/decisions.json", "decision_id"),
        ("paper/artifact_registry.json", "id"),
        ("paper/figures.json", "figure_id"),
        ("workflow/human_reviews.json", "review_id"),
    ):
        try:
            items = records(root, rel)
            errors.extend(unique_ids(items, key, rel))
        except ValueError as exc:
            errors.append(str(exc))

    claims = csv_records(root, "paper/claim_registry.csv")
    figures = csv_records(root, "paper/figure_registry.csv")
    errors.extend(unique_ids(claims, "claim_id", "paper/claim_registry.csv"))
    errors.extend(unique_ids(figures, "figure_id", "paper/figure_registry.csv"))

    try:
        index(records(root, "knowledge/sources/source_registry.json"), "source_id")
        decisions = index(records(root, "logs/decisions.json"), "decision_id")
        experiments = index(records(root, "experiments/registry.json"), "experiment_id")
        figure_ids = {row.get("figure_id") for row in figures} | {item.get("figure_id") for item in records(root, "paper/figures.json")}
    except ValueError as exc:
        errors.append(str(exc))
        decisions, experiments, figure_ids = {}, {}, set()

    for row in claims:
        for fig in [part.strip() for part in (row.get("figure_ids") or "").split(";") if part.strip()]:
            if fig not in figure_ids:
                errors.append(f"{row.get('claim_id')}: unresolved figure {fig}")
        for decision in [part.strip() for part in (row.get("decision_ids") or "").split(";") if part.strip()]:
            if decision not in decisions:
                errors.append(f"{row.get('claim_id')}: unresolved decision {decision}")
        for evidence in [part.strip() for part in (row.get("evidence_files") or "").split(";") if part.strip()]:
            if not (root / evidence).exists():
                errors.append(f"{row.get('claim_id')}: missing evidence {evidence}")

    for exp in experiments.values():
        for rel in exp.get("result_files", []):
            if exp.get("status") == "succeeded" and not (root / rel).is_file():
                errors.append(f"{exp.get('experiment_id')}: missing result {rel}")

    try:
        from knowledge import knowledge_errors
        errors.extend(knowledge_errors(root))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        errors.append(f"knowledge audit failed: {exc}")

    state = load_json(root / "workflow" / "state.json", {}) or {}
    current = canonicalize(state.get("state"))
    issues = load_json(root / "audit" / "issues.json", []) or []
    open_p0 = [item.get("issue_id") for item in issues if isinstance(item, dict) and item.get("severity") == "P0" and item.get("status") != "resolved"]
    snapshot = load_json(root / "compliance" / "rules" / "current.json")
    blocked = snapshot is None or snapshot.get("human_review_status") != "verified"
    if current == "FINAL":
        if open_p0:
            errors.append(f"FINAL with unresolved P0: {open_p0}")
        if blocked:
            errors.append("FINAL with blocked compliance")
        if state.get("invalidated_artifacts"):
            errors.append("FINAL with invalidated artifacts")

    log_path = root / "logs" / "ai_usage.jsonl"
    records_exist = log_path.is_file() and any(True for _ in read_jsonl(log_path))
    disclosure = root / "support_materials" / "AI工具使用详情.md"
    if disclosure.is_file() and disclosure.stat().st_size > 0 and not records_exist:
        if "占位" not in disclosure.read_text(encoding="utf-8"):
            errors.append("disclosure generated from nonexistent logs")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    errors = check(args.root.resolve())
    if errors:
        print("INTEGRITY = FAIL")
        for item in errors:
            print(f"- {item}")
        return 1
    print("INTEGRITY = PASS")
    print(f"- skills: {len(SKILLS)}")
    print(f"- schemas: {len(SCHEMA_NAMES)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

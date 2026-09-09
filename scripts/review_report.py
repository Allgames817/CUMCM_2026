"""Validate supplied reviewer judgments. This script never invents scores."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from project_lib import ROOT, load_json, now_iso, write_json_atomic
from registry_lib import validate

DIMENSIONS = (
    "problem_understanding", "assumptions", "model_appropriateness", "mathematical_rigor",
    "model_originality", "implementation_credibility", "baseline_quality", "validation_quality",
    "sensitivity_robustness", "result_usefulness", "visualization_quality", "paper_structure",
    "clarity", "evidence_traceability", "reproducibility", "references", "compliance",
)


def render(root: Path, scorecard: dict) -> None:
    findings = scorecard.get("findings", [])
    for item in findings:
        validate("review_finding", item, root)
        if item.get("criterion_class") == "OFFICIAL_CRITERION" and not item.get("source_ids"):
            raise ValueError(f"{item.get('finding_id')}: official criterion needs source_ids")
    if scorecard.get("official_score") not in (None, "UNKNOWN"):
        raise ValueError("Do not invent an official score unless a verified official rubric defines one")
    missing = [name for name in DIMENSIONS if name not in (scorecard.get("dimensions") or {})]
    if missing:
        raise ValueError(f"scorecard missing dimensions: {missing}")
    top = scorecard.get("top_three") or []
    known = {item["finding_id"] for item in findings}
    if any(item not in known for item in top):
        raise ValueError("top_three must reference existing findings")
    review_dir = root / "review"
    review_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(review_dir / "scorecard.json", scorecard)
    lines = [
        "# Reviewer report", "",
        f"- Generated: {now_iso()}",
        f"- Status: {scorecard.get('status', 'UNKNOWN')}",
        f"- Official score: {scorecard.get('official_score')}",
        f"- Criterion classes must stay attributed; this file is not an award prediction.", "",
        "## Dimensions", "",
    ]
    for name in DIMENSIONS:
        lines.append(f"- `{name}`: {scorecard['dimensions'][name]}")
    lines.extend(["", "## Findings", ""])
    for item in findings:
        lines.extend([
            f"### {item['finding_id']}", "",
            f"- Dimension: {item['dimension']}",
            f"- Class: {item['criterion_class']}",
            f"- Severity: {item['severity']}",
            f"- Strength: {item['strength']}",
            f"- Weakness: {item['weakness']}",
            f"- Evidence: {', '.join(item['evidence'])}",
            f"- Expected award impact: {item['expected_award_impact']}",
            f"- Remediation: {item['recommended_remediation']}",
            f"- Destination: {item['destination_skill']}",
            f"- Verification: {item['verification_method']}", "",
        ])
    (review_dir / "reviewer_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    queue = ["# Improvement queue", "", "Highest-value substantive repairs first. Cosmetic items stay at the bottom.", ""]
    for finding_id in top:
        item = next(entry for entry in findings if entry["finding_id"] == finding_id)
        queue.append(f"1. `{finding_id}` → {item['destination_skill']}: {item['recommended_remediation']}")
    (review_dir / "improvement_queue.md").write_text("\n".join(queue) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--scorecard", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    path = args.scorecard if args.scorecard.is_absolute() else root / args.scorecard
    scorecard = load_json(path)
    if not isinstance(scorecard, dict):
        print("FAIL: scorecard must be a JSON object of human/specialist judgments")
        return 2
    try:
        render(root, scorecard)
    except ValueError as exc:
        print(f"FAIL: {exc}")
        return 1
    print("REVIEW_REPORT = PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

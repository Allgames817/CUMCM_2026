from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from check_integrity import check as check_integrity  # noqa: E402
from final_gate import check_project  # noqa: E402


REQUIRED_DIRS = [
    "problem", "data/raw", "data/processed", "models", "src", "experiments", "results",
    "figures", "paper", "references", "audit", "logs", "support_materials", "retrospective",
    "knowledge", "workflow", ".agents/skills", "schemas", "review", "compliance", "configs",
]
SKILLS = [
    "cumcm-problem-framing", "cumcm-knowledge-retrieval", "cumcm-model-design",
    "cumcm-data-experiment", "cumcm-visualization", "cumcm-paper-architect",
    "cumcm-reviewer", "cumcm-audit-debug", "cumcm-ai-disclosure",
    "cumcm-orchestrator", "cumcm-retrospective",
]


def main() -> int:
    failures: list[str] = []
    for rel in REQUIRED_DIRS:
        if not (ROOT / rel).is_dir():
            failures.append(f"missing directory: {rel}")
    for name in SKILLS:
        path = ROOT / ".agents" / "skills" / name / "SKILL.md"
        if not path.is_file():
            failures.append(f"missing skill: {name}")
            continue
        content = path.read_text(encoding="utf-8")
        match = re.match(r"^---\n(.*?)\n---\n", content, re.DOTALL)
        if not match or f"name: {name}" not in match.group(1) or "description:" not in match.group(1):
            failures.append(f"invalid frontmatter: {name}")
    for rel in ("workflow/state.json", "workflow/final_gate_config.json", "workflow/compliance_review.json", "audit/issues.json"):
        try:
            json.loads((ROOT / rel).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            failures.append(f"invalid JSON {rel}: {exc}")
    expected_headers = {
        "logs/experiment_log.csv": {"experiment_id", "dataset_hash", "random_seed", "command", "environment", "metrics", "output_files"},
        "paper/figure_registry.csv": {"figure_id", "source_script", "source_data", "status"},
    }
    for rel, required in expected_headers.items():
        try:
            with (ROOT / rel).open("r", encoding="utf-8-sig", newline="") as handle:
                headers = set(next(csv.reader(handle)))
            if not required <= headers:
                failures.append(f"missing CSV columns in {rel}: {sorted(required - headers)}")
        except (OSError, StopIteration) as exc:
            failures.append(f"invalid CSV {rel}: {exc}")
    integrity = check_integrity(ROOT)
    failures.extend(f"integrity: {item}" for item in integrity)
    gate_results = check_project(ROOT)
    if all(item["status"] == "PASS" for item in gate_results):
        failures.append("unsafe bootstrap: final gate unexpectedly passes before a problem is registered")
    if failures:
        print("SMOKE_TEST = FAIL")
        for item in failures:
            print(f"- {item}")
        return 1
    print("SMOKE_TEST = PASS")
    print(f"- required directories: {len(REQUIRED_DIRS)}")
    print(f"- skills: {len(SKILLS)}")
    print("- JSON/CSV schemas readable")
    print("- bootstrap FINAL gate safely blocks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from project_lib import ROOT, now_iso, sha256_file


def check(root: Path) -> tuple[list[str], int]:
    log_path = root / "logs" / "experiment_log.csv"
    problems: list[str] = []
    successful = 0
    if not log_path.is_file():
        return ["experiment log is missing"], 0
    with log_path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if row.get("status") != "succeeded":
                continue
            successful += 1
            experiment_id = row.get("experiment_id", "UNKNOWN")
            try:
                hashes = json.loads(row.get("dataset_hash") or "{}")
                outputs = json.loads(row.get("output_files") or "[]")
                command = json.loads(row.get("command") or "[]")
                environment = json.loads(row.get("environment") or "{}")
            except json.JSONDecodeError as exc:
                problems.append(f"{experiment_id}: invalid JSON in log ({exc})")
                continue
            if not command:
                problems.append(f"{experiment_id}: reproduction command is empty")
            if row.get("environment") in (None, ""):
                problems.append(f"{experiment_id}: environment was not recorded")
            elif environment and not isinstance(environment, dict):
                problems.append(f"{experiment_id}: environment must be a JSON object")
            for rel, expected in hashes.items():
                path = root / rel
                if not path.is_file():
                    problems.append(f"{experiment_id}: dataset missing: {rel}")
                elif sha256_file(path) != expected:
                    problems.append(f"{experiment_id}: dataset hash changed: {rel}")
            for item in outputs:
                rel = item.get("path") if isinstance(item, dict) else str(item)
                if rel and not (root / rel).exists():
                    problems.append(f"{experiment_id}: output missing: {rel}")
                expected = item.get("sha256") if isinstance(item, dict) else None
                if rel and expected and (root / rel).is_file() and sha256_file(root / rel) != expected:
                    problems.append(f"{experiment_id}: output hash changed: {rel}")
    if successful == 0:
        problems.append("no successful experiment is recorded")
    return problems, successful


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate logged inputs, commands, and outputs.")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    root = args.root.resolve()
    problems, successful = check(root)
    status = "PASS" if not problems else "FAIL"
    lines = ["# Reproducibility report", "", f"- Checked: {now_iso()}", f"- Successful logged experiments: {successful}", f"- Status: **{status}**", ""]
    lines.extend(["## Findings", ""] + ([f"- {item}" for item in problems] if problems else ["- No blocking inconsistency found."]))
    (root / "audit").mkdir(parents=True, exist_ok=True)
    (root / "audit" / "reproducibility_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(status)
    for item in problems:
        print(f"- {item}")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import subprocess
import sys
import uuid
from pathlib import Path

from project_lib import ROOT, git_commit, now_iso, relative, sha256_file


FIELDS = [
    "experiment_id", "timestamp", "problem_id", "model", "dataset", "dataset_hash",
    "git_commit", "random_seed", "parameters", "command", "environment", "metrics",
    "output_files", "notes", "status", "return_code",
]


def parse_json_object(value: str, label: str) -> dict:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{label} must be valid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise SystemExit(f"{label} must be a JSON object")
    return parsed


def append_row(log_path: Path, row: dict[str, object]) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not log_path.exists() or log_path.stat().st_size == 0
    with log_path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        if write_header:
            writer.writeheader()
        writer.writerow(row)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run and log a reproducible CUMCM experiment.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--experiment-id", default=None)
    parser.add_argument("--problem-id", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--dataset", action="append", required=True)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--parameters", default="{}", help="JSON object")
    parser.add_argument("--metrics-file", type=Path)
    parser.add_argument("--output", action="append", default=[])
    parser.add_argument("--notes", default="")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="Command after --")
    args = parser.parse_args()

    root = args.root.resolve()
    command = args.command[1:] if args.command and args.command[0] == "--" else args.command
    if not command:
        parser.error("provide an executable command after --")

    parameters = parse_json_object(args.parameters, "--parameters")
    datasets: list[str] = []
    hashes: dict[str, str] = {}
    for value in args.dataset:
        path = Path(value)
        path = path if path.is_absolute() else root / path
        if not path.is_file():
            print(f"Dataset not found: {path}", file=sys.stderr)
            return 2
        rel = relative(path, root)
        datasets.append(rel)
        hashes[rel] = sha256_file(path)

    environment = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "executable": sys.executable,
        "requirements_sha256": sha256_file(root / "requirements.txt") if (root / "requirements.txt").is_file() else None,
    }
    child_env = os.environ.copy()
    child_env["PYTHONHASHSEED"] = str(args.seed)
    child_env["CUMCM_RANDOM_SEED"] = str(args.seed)
    completed = subprocess.run(command, cwd=root, env=child_env, check=False)

    metrics: dict = {}
    if args.metrics_file:
        metrics_path = args.metrics_file if args.metrics_file.is_absolute() else root / args.metrics_file
        if metrics_path.is_file():
            metrics = json.loads(metrics_path.read_text(encoding="utf-8"))

    outputs = []
    for value in args.output:
        path = Path(value)
        path = path if path.is_absolute() else root / path
        outputs.append({"path": relative(path, root), "exists": path.exists(), "sha256": sha256_file(path) if path.is_file() else None})

    experiment_id = args.experiment_id or f"exp_{now_iso()[0:10].replace('-', '')}_{uuid.uuid4().hex[:8]}"
    row = {
        "experiment_id": experiment_id,
        "timestamp": now_iso(),
        "problem_id": args.problem_id,
        "model": args.model,
        "dataset": json.dumps(datasets, ensure_ascii=False),
        "dataset_hash": json.dumps(hashes, ensure_ascii=False, sort_keys=True),
        "git_commit": git_commit(root),
        "random_seed": args.seed,
        "parameters": json.dumps(parameters, ensure_ascii=False, sort_keys=True),
        "command": json.dumps(command, ensure_ascii=False),
        "environment": json.dumps(environment, ensure_ascii=False, sort_keys=True),
        "metrics": json.dumps(metrics, ensure_ascii=False, sort_keys=True),
        "output_files": json.dumps(outputs, ensure_ascii=False, sort_keys=True),
        "notes": args.notes,
        "status": "succeeded" if completed.returncode == 0 else "failed",
        "return_code": completed.returncode,
    }
    append_row(root / "logs" / "experiment_log.csv", row)
    print(json.dumps({"experiment_id": experiment_id, "status": row["status"], "return_code": completed.returncode}, ensure_ascii=False))
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())

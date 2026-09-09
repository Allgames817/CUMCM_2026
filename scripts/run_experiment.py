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

from project_lib import ROOT, git_commit, load_json, now_iso, relative, sha256_file, write_json_atomic
from registry_lib import local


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


def register(root: Path, record: dict) -> None:
    path = root / "experiments" / "registry.json"
    existing = load_json(path, []) or []
    if not isinstance(existing, list):
        existing = []
    existing = [item for item in existing if item.get("experiment_id") != record["experiment_id"]]
    existing.append(record)
    write_json_atomic(path, existing)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run and log a reproducible CUMCM experiment.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--experiment-id", default=None)
    parser.add_argument("--problem-id")
    parser.add_argument("--question-id")
    parser.add_argument("--model", required=True)
    parser.add_argument("--dataset", action="append", required=True)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--parameters", default="{}", help="JSON object")
    parser.add_argument("--metrics-file", type=Path)
    parser.add_argument("--output", action="append", default=[])
    parser.add_argument("--notes", default="")
    parser.add_argument("--hypothesis", default="UNKNOWN")
    parser.add_argument("--role", default="main", choices=("baseline", "main", "backup", "validation", "sensitivity", "robustness", "ablation", "diagnostic"))
    parser.add_argument("--decision-id", action="append", default=[])
    parser.add_argument("--code", action="append", default=[])
    parser.add_argument("command", nargs=argparse.REMAINDER, help="Command after --")
    args = parser.parse_args()

    root = args.root.resolve()
    question_id = args.question_id or args.problem_id
    if not question_id:
        parser.error("provide --question-id or --problem-id")
    command = args.command[1:] if args.command and args.command[0] == "--" else args.command
    if not command:
        parser.error("provide an executable command after --")

    parameters = parse_json_object(args.parameters, "--parameters")
    datasets: list[str] = []
    hashes: dict[str, str] = {}
    for value in args.dataset:
        path = local(root, value)
        if not path.is_file():
            print(f"Dataset not found: {path}", file=sys.stderr)
            return 2
        rel = relative(path, root)
        datasets.append(rel)
        hashes[rel] = sha256_file(path)

    for value in args.output:
        out = local(root, value)
        if out.exists():
            print(f"Refusing to overwrite existing output: {relative(out, root)}", file=sys.stderr)
            return 2

    code_hashes = {}
    for value in args.code:
        path = local(root, value)
        if path.is_file():
            code_hashes[relative(path, root)] = sha256_file(path)

    environment = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "executable": sys.executable,
        "requirements_sha256": sha256_file(root / "requirements.txt") if (root / "requirements.txt").is_file() else None,
    }
    child_env = os.environ.copy()
    child_env["PYTHONHASHSEED"] = str(args.seed)
    child_env["CUMCM_RANDOM_SEED"] = str(args.seed)
    started = now_iso()
    started_stamp = Path(args.metrics_file).stat().st_mtime if args.metrics_file and (args.metrics_file if args.metrics_file.is_absolute() else root / args.metrics_file).exists() else None
    completed = subprocess.run(command, cwd=root, env=child_env, check=False)
    finished = now_iso()

    metrics: dict = {}
    if args.metrics_file and completed.returncode == 0:
        metrics_path = args.metrics_file if args.metrics_file.is_absolute() else root / args.metrics_file
        if metrics_path.is_file() and (started_stamp is None or metrics_path.stat().st_mtime >= started_stamp):
            metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        elif metrics_path.is_file():
            print("Ignoring stale metrics file that was not updated by this run", file=sys.stderr)

    outputs = []
    output_hashes = {}
    missing_outputs = False
    for value in args.output:
        path = local(root, value)
        rel = relative(path, root)
        exists = path.is_file()
        digest = sha256_file(path) if exists else None
        outputs.append({"path": rel, "exists": exists, "sha256": digest})
        if exists:
            output_hashes[rel] = digest
        else:
            missing_outputs = True

    if completed.returncode != 0:
        status = "failed"
        metrics = {}
    elif missing_outputs:
        status = "unavailable"
        metrics = {}
    else:
        status = "succeeded"

    experiment_id = args.experiment_id or f"exp_{now_iso()[0:10].replace('-', '')}_{uuid.uuid4().hex[:8]}"
    row = {
        "experiment_id": experiment_id,
        "timestamp": finished,
        "problem_id": question_id,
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
        "status": status,
        "return_code": completed.returncode,
    }
    append_row(root / "logs" / "experiment_log.csv", row)
    register(root, {
        "experiment_id": experiment_id,
        "question_id": question_id,
        "model_id": args.model,
        "hypothesis": args.hypothesis,
        "code_entrypoint": command[0] if command else "UNKNOWN",
        "started_at": started,
        "finished_at": finished,
        "notes": args.notes,
        "config": parameters,
        "input_hashes": hashes,
        "random_seed": args.seed,
        "environment": environment,
        "status": status,
        "metrics": metrics,
        "result_files": [item["path"] for item in outputs if item["exists"]],
        "figure_candidates": [],
        "decision_ids": args.decision_id,
        "command": command,
        "output_hashes": output_hashes,
        "code_hashes": code_hashes,
        "role": args.role,
        "return_code": completed.returncode,
    })
    print(json.dumps({"experiment_id": experiment_id, "status": status, "return_code": completed.returncode}, ensure_ascii=False))
    return 0 if status == "succeeded" else (completed.returncode or 1)


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import argparse
from pathlib import Path

from project_lib import ROOT, load_json, now_iso, relative, sha256_file, write_json_atomic


def start(root: Path, problem_id: str, problem_files: list[Path], actor: str) -> dict:
    root = root.resolve()
    state_path = root / "workflow" / "state.json"
    state = load_json(state_path, {})
    if state.get("state") != "INIT":
        raise ValueError(f"competition intake requires INIT state, found {state.get('state')!r}")
    if state.get("problem_id") not in (None, problem_id):
        raise ValueError(f"INIT is already bound to problem {state.get('problem_id')!r}")
    manifest_files = []
    for value in problem_files:
        path = value if value.is_absolute() else root / value
        if not path.is_file():
            raise FileNotFoundError(path)
        manifest_files.append({"path": relative(path, root), "sha256": sha256_file(path), "bytes": path.stat().st_size})
    if not manifest_files:
        raise ValueError("at least one problem statement or attachment is required")
    timestamp = now_iso()
    manifest = {
        "schema_version": 1,
        "problem_id": problem_id,
        "registered_at": timestamp,
        "registered_by": actor,
        "files": manifest_files,
        "next_action": "Transition to PROBLEM_RECEIVED, then invoke $cumcm-problem-framing; do not select algorithms yet.",
    }
    write_json_atomic(root / "problem" / "source_manifest.json", manifest)
    state.update({
        "problem_id": problem_id,
        "updated_at": timestamp,
        "updated_by": actor,
        "reason": "Contest source files registered and hashed; problem framing is next.",
        "source_manifest": "problem/source_manifest.json",
    })
    write_json_atomic(state_path, state)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Register and hash the official contest statement/attachments without advancing the workflow.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--problem-id", required=True)
    parser.add_argument("--problem-file", action="append", type=Path, required=True)
    parser.add_argument("--actor", required=True, help="Human/team member performing intake")
    args = parser.parse_args()
    try:
        manifest = start(args.root, args.problem_id, args.problem_file, args.actor)
    except (ValueError, FileNotFoundError) as exc:
        print(f"START_COMPETITION = FAIL: {exc}")
        return 2
    print("START_COMPETITION = PASS")
    print(f"- problem_id: {manifest['problem_id']}")
    print(f"- hashed files: {len(manifest['files'])}")
    print("- next: invoke $cumcm-problem-framing")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

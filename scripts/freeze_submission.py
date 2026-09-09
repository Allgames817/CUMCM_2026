"""Hash the configured submission package. Only valid from FINAL."""
from __future__ import annotations

import argparse
from pathlib import Path

from project_lib import ROOT, load_json, now_iso, sha256_file, write_json_atomic
from update_state import canonicalize


def freeze(root: Path, actor: str) -> dict:
    state = load_json(root / "workflow" / "state.json", {}) or {}
    if canonicalize(state.get("state")) != "FINAL":
        raise ValueError(f"freeze requires FINAL, found {state.get('state')!r}")
    config = load_json(root / "workflow" / "final_gate_config.json", {}) or {}
    files = list(config.get("final_documents", [])) + list(config.get("required_support_files", []))
    manifest = []
    for rel in files:
        path = root / rel
        if not path.is_file():
            raise ValueError(f"missing submission file: {rel}")
        manifest.append({"path": rel, "sha256": sha256_file(path), "bytes": path.stat().st_size})
    payload = {"frozen_at": now_iso(), "frozen_by": actor, "files": manifest}
    write_json_atomic(root / "support_materials" / "freeze_manifest.json", payload)
    timestamp = payload["frozen_at"]
    state.setdefault("history", []).append({
        "from": state.get("state"), "to": "FROZEN", "timestamp": timestamp,
        "actor": actor, "reason": "Submission package hashed and frozen.", "issue_ids": [],
    })
    state.update({"state": "FROZEN", "updated_at": timestamp, "updated_by": actor, "reason": "Submission frozen."})
    write_json_atomic(root / "workflow" / "state.json", state)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--actor", required=True)
    args = parser.parse_args()
    try:
        payload = freeze(args.root.resolve(), args.actor)
    except ValueError as exc:
        print(f"FREEZE = FAIL: {exc}")
        return 2
    print("FREEZE = PASS")
    print(f"- files: {len(payload['files'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

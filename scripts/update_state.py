from __future__ import annotations

import argparse
from pathlib import Path

from project_lib import ROOT, load_json, now_iso, write_json_atomic


FORWARD = {
    "INIT": {"PROBLEM_FRAMED"},
    "PROBLEM_FRAMED": {"MODEL_DESIGNED"},
    "MODEL_DESIGNED": {"BASELINE_RUNNING"},
    "BASELINE_RUNNING": {"EXPERIMENTING"},
    "EXPERIMENTING": {"RESULTS_STABLE"},
    "RESULTS_STABLE": {"PAPER_STRUCTURED"},
    "PAPER_STRUCTURED": {"PAPER_DRAFTED"},
    "PAPER_DRAFTED": {"AUDITING"},
    "AUDITING": {"REVISION"},
    "REVISION": {"AUDITING"},
    "FINAL": {"RETROSPECTIVE"},
}
ROLLBACK_FROM_AUDIT = {"PROBLEM_FRAMED", "MODEL_DESIGNED", "BASELINE_RUNNING", "EXPERIMENTING", "PAPER_STRUCTURED"}


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply an auditable CUMCM workflow state transition.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--to", required=True)
    parser.add_argument("--reason", required=True)
    parser.add_argument("--actor", required=True)
    parser.add_argument("--issue-id", action="append", default=[])
    parser.add_argument("--invalidate", action="append", default=[])
    args = parser.parse_args()
    root = args.root.resolve()
    path = root / "workflow" / "state.json"
    state = load_json(path)
    if not isinstance(state, dict) or "state" not in state:
        print("Invalid or missing workflow/state.json")
        return 2
    current = state["state"]
    target = args.to.upper()
    if target == "FINAL":
        print("FINAL may only be entered with scripts/final_gate.py --promote")
        return 2
    allowed = target in FORWARD.get(current, set()) or (current == "AUDITING" and target in ROLLBACK_FROM_AUDIT)
    if not allowed:
        print(f"Illegal transition: {current} -> {target}")
        return 2
    timestamp = now_iso()
    state.setdefault("history", []).append({"from": current, "to": target, "timestamp": timestamp, "actor": args.actor, "reason": args.reason, "issue_ids": args.issue_id})
    state["state"] = target
    state["updated_at"] = timestamp
    state["updated_by"] = args.actor
    state["reason"] = args.reason
    if args.issue_id:
        state["active_issue_ids"] = sorted(set(state.get("active_issue_ids", []) + args.issue_id))
    if args.invalidate:
        state["invalidated_artifacts"] = sorted(set(state.get("invalidated_artifacts", []) + args.invalidate))
    write_json_atomic(path, state)
    print(f"{current} -> {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

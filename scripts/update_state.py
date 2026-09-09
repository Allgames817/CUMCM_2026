from __future__ import annotations

import argparse
from pathlib import Path

from project_lib import ROOT, load_json, now_iso, write_json_atomic

ALIASES = {
    "MODEL_DESIGNED": "MODEL_CANDIDATES_READY",
    "BASELINE_RUNNING": "BASELINE_READY",
    "EXPERIMENTING": "MAIN_MODEL_RUNNING",
    "RESULTS_STABLE": "CORE_RESULTS_STABLE",
    "PAPER_STRUCTURED": "PAPER_ARCHITECTED",
    "PAPER_DRAFTED": "DRAFT_READY",
    "AUDITING": "AUDITED",
}

FORWARD = {
    "INIT": {"PROBLEM_RECEIVED", "PROBLEM_FRAMED"},
    "PROBLEM_RECEIVED": {"PROBLEM_FRAMED"},
    "PROBLEM_FRAMED": {"MODEL_CANDIDATES_READY"},
    "MODEL_CANDIDATES_READY": {"BASELINE_READY"},
    "BASELINE_READY": {"MAIN_MODEL_RUNNING"},
    "MAIN_MODEL_RUNNING": {"CORE_RESULTS_STABLE"},
    "CORE_RESULTS_STABLE": {"VALIDATION_READY"},
    "VALIDATION_READY": {"PAPER_ARCHITECTED"},
    "PAPER_ARCHITECTED": {"DRAFT_READY"},
    "DRAFT_READY": {"REVIEWED"},
    "REVIEWED": {"AUDITED"},
    "AUDITED": {"COMPLIANCE_READY", "REVISION"},
    "REVISION": {"AUDITED", "REVIEWED"},
    "COMPLIANCE_READY": set(),
    "FINAL": {"FROZEN"},
    "FROZEN": {"RETROSPECTIVE"},
    "RETROSPECTIVE": set(),
}

ROLLBACK = {
    "AUDITED": {
        "PROBLEM_FRAMED", "MODEL_CANDIDATES_READY", "BASELINE_READY",
        "MAIN_MODEL_RUNNING", "VALIDATION_READY", "PAPER_ARCHITECTED",
        "DRAFT_READY", "REVIEWED",
    },
    "REVIEWED": {"PAPER_ARCHITECTED", "DRAFT_READY", "VALIDATION_READY", "MAIN_MODEL_RUNNING"},
    "REVISION": {
        "PROBLEM_FRAMED", "MODEL_CANDIDATES_READY", "BASELINE_READY",
        "MAIN_MODEL_RUNNING", "VALIDATION_READY", "PAPER_ARCHITECTED",
        "DRAFT_READY", "REVIEWED", "AUDITED",
    },
}

PRE_FINAL = {"AUDITING", "AUDITED", "COMPLIANCE_READY"}


def canonicalize(name: str | None) -> str:
    value = (name or "").upper()
    return ALIASES.get(value, value)


def allowed_transition(current: str, target: str) -> bool:
    current, target = canonicalize(current), canonicalize(target)
    if target == "FINAL":
        return False
    return target in FORWARD.get(current, set()) or target in ROLLBACK.get(current, set())


def approved_subjects(root: Path) -> set[str]:
    reviews = load_json(root / "workflow" / "human_reviews.json", []) or []
    return {item.get("subject") for item in reviews if isinstance(item, dict) and item.get("decision") == "approved"}


def check_gate(root: Path, target: str) -> list[str]:
    gates = load_json(root / "workflow" / "stage_gates.json", {}) or {}
    gate = gates.get(canonicalize(target), {})
    errors: list[str] = []
    for rel in gate.get("required_files", []):
        path = root / rel
        if not path.is_file() or path.stat().st_size == 0:
            errors.append(f"missing required file: {rel}")
    for rel in gate.get("nonempty_json_arrays", []):
        data = load_json(root / rel, [])
        if not isinstance(data, list) or not data:
            errors.append(f"empty required registry: {rel}")
    if gate.get("enforce_human_reviews"):
        missing = set(gate.get("human_subjects", [])) - approved_subjects(root)
        if missing:
            errors.append(f"missing human approval: {sorted(missing)}")
    return errors


def apply_transition(root: Path, target: str, reason: str, actor: str, issue_ids: list[str], invalidate: list[str]) -> tuple[str, str]:
    path = root / "workflow" / "state.json"
    state = load_json(path)
    if not isinstance(state, dict) or "state" not in state:
        raise ValueError("Invalid or missing workflow/state.json")
    current = canonicalize(state["state"])
    dest = canonicalize(target)
    if dest == "FINAL":
        raise ValueError("FINAL may only be entered with scripts/final_gate.py --promote")
    if not allowed_transition(current, dest):
        raise ValueError(f"Illegal transition: {current} -> {dest}")
    errors = check_gate(root, dest)
    if errors:
        raise ValueError("; ".join(errors))
    timestamp = now_iso()
    state.setdefault("history", []).append({
        "from": state["state"], "to": dest, "timestamp": timestamp,
        "actor": actor, "reason": reason, "issue_ids": issue_ids,
    })
    state["state"] = dest
    state["updated_at"] = timestamp
    state["updated_by"] = actor
    state["reason"] = reason
    if issue_ids:
        state["active_issue_ids"] = sorted(set(state.get("active_issue_ids", []) + issue_ids))
    if invalidate:
        state["invalidated_artifacts"] = sorted(set(state.get("invalidated_artifacts", []) + invalidate))
    write_json_atomic(path, state)
    return current, dest


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply an auditable CUMCM workflow state transition.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--to", required=True)
    parser.add_argument("--reason", required=True)
    parser.add_argument("--actor", required=True)
    parser.add_argument("--issue-id", action="append", default=[])
    parser.add_argument("--invalidate", action="append", default=[])
    args = parser.parse_args()
    try:
        current, dest = apply_transition(args.root.resolve(), args.to, args.reason, args.actor, args.issue_id, args.invalidate)
    except ValueError as exc:
        print(str(exc))
        return 2
    print(f"{current} -> {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import argparse
import json
from pathlib import Path

from project_lib import ROOT, read_jsonl


VALID_REVIEW_STATUSES = {"pending", "verified", "rejected"}
CORE_CATEGORY = "CORE_ANALYSIS"
CORE_CATEGORIES = {
    CORE_CATEGORY,
    "MODEL_BRAINSTORMING",
    "MATHEMATICAL_DERIVATION",
    "DATA_ANALYSIS",
    "ALGORITHM_DESIGN",
    "RESULT_INTERPRETATION",
}


def is_core_record(record: dict) -> bool:
    """Classify new records by category while preserving legacy core_work behavior."""
    category = str(record.get("category", "")).strip().upper()
    if category:
        return category in CORE_CATEGORIES
    value = record.get("core_work", True)
    if isinstance(value, str):
        return value.strip().lower() not in {"false", "0", "no", "non-core", "non_core"}
    return bool(value)


def find_pending(path: Path, include_all: bool = False) -> tuple[list[dict], list[str]]:
    pending: list[dict] = []
    errors: list[str] = []
    try:
        for line_number, record in read_jsonl(path):
            status = str(record.get("human_review_status", "")).strip().lower()
            if status not in VALID_REVIEW_STATUSES:
                errors.append(f"line {line_number}: invalid human_review_status")
            if status == "pending" and (include_all or is_core_record(record)):
                pending.append({
                    "line": line_number,
                    "stage": record.get("stage"),
                    "purpose": record.get("purpose"),
                    "category": record.get("category", CORE_CATEGORY if is_core_record(record) else "LEGACY_NON_CORE"),
                })
    except (json.JSONDecodeError, OSError) as exc:
        errors.append(str(exc))
    return pending, errors


def find_manual_confirmations(path: Path) -> list[dict]:
    confirmations: list[dict] = []
    try:
        for line_number, record in read_jsonl(path):
            model_unknown = str(record.get("model", "")).strip().upper() == "UNKNOWN"
            flagged = record.get("model_confirmation_status") == "NEEDS_MANUAL_CONFIRMATION"
            if model_unknown or flagged:
                confirmations.append({"line": line_number, "tool": record.get("tool"), "model": record.get("model")})
    except (json.JSONDecodeError, OSError):
        return []
    return confirmations


def main() -> int:
    parser = argparse.ArgumentParser(description="Block unresolved AI-assisted core work.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--all", action="store_true", help="Also block non-core pending records")
    args = parser.parse_args()
    pending, errors = find_pending(args.root.resolve() / "logs" / "ai_usage.jsonl", args.all)
    confirmations = find_manual_confirmations(args.root.resolve() / "logs" / "ai_usage.jsonl")
    print(json.dumps({"pending": pending, "errors": errors, "needs_manual_confirmation": confirmations}, ensure_ascii=False, indent=2))
    return 0 if not pending and not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())

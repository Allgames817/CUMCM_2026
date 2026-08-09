from __future__ import annotations

import argparse
import json
from pathlib import Path

from project_lib import ROOT, read_jsonl


def find_pending(path: Path, include_all: bool = False) -> tuple[list[dict], list[str]]:
    pending: list[dict] = []
    errors: list[str] = []
    try:
        for line_number, record in read_jsonl(path):
            if record.get("human_review_status") not in {"pending", "verified", "rejected"}:
                errors.append(f"line {line_number}: invalid human_review_status")
            if record.get("human_review_status") == "pending" and (include_all or record.get("core_work", True)):
                pending.append({"line": line_number, "stage": record.get("stage"), "purpose": record.get("purpose")})
    except (json.JSONDecodeError, OSError) as exc:
        errors.append(str(exc))
    return pending, errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Block unresolved AI-assisted core work.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--all", action="store_true", help="Also block non-core pending records")
    args = parser.parse_args()
    pending, errors = find_pending(args.root.resolve() / "logs" / "ai_usage.jsonl", args.all)
    print(json.dumps({"pending": pending, "errors": errors}, ensure_ascii=False, indent=2))
    return 0 if not pending and not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import argparse
import json
from pathlib import Path

from project_lib import ROOT, now_iso


STATUSES = ("pending", "verified", "rejected")


def csv_list(value: str) -> list[str]:
    return [item.strip().replace("\\", "/") for item in value.split(",") if item.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description="Append one auditable AI-use record.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--tool", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--skill", required=True)
    parser.add_argument("--purpose", required=True)
    parser.add_argument("--stage", required=True)
    parser.add_argument("--prompt-summary", required=True)
    parser.add_argument("--output-summary", required=True)
    parser.add_argument("--files-read", default="")
    parser.add_argument("--files-modified", default="")
    parser.add_argument("--ai-suggestion", required=True)
    parser.add_argument("--adopted", choices=("yes", "no", "partial"), required=True)
    parser.add_argument("--human-modification", required=True)
    parser.add_argument("--verification-method", required=True)
    parser.add_argument("--human-review-status", choices=STATUSES, default="pending")
    parser.add_argument("--core", action="store_true", help="Mark model/formula/algorithm/data/numeric/statistical core work")
    args = parser.parse_args()

    adopted_map = {"yes": "accepted", "no": "rejected", "partial": "modified"}
    timestamp = now_iso()
    files_modified = csv_list(args.files_modified)
    record = {
        "interaction_id": f"ai_{timestamp.replace(':', '').replace('-', '')}",
        "timestamp": timestamp,
        "tool": args.tool,
        "model": args.model,
        "model_or_tool": f"{args.tool}/{args.model}",
        "skill": args.skill,
        "purpose": args.purpose,
        "task": args.purpose,
        "stage": args.stage,
        "prompt_summary": args.prompt_summary,
        "input_summary": args.prompt_summary,
        "output_summary": args.output_summary,
        "files_read": csv_list(args.files_read),
        "files_modified": files_modified,
        "files_affected": files_modified,
        "ai_suggestion": args.ai_suggestion,
        "adopted": args.adopted,
        "accepted_rejected_modified": adopted_map[args.adopted],
        "human_modification": args.human_modification,
        "human_correction": args.human_modification,
        "verification_method": args.verification_method,
        "human_review_status": args.human_review_status,
        "human_verified": args.human_review_status == "verified",
        "decision_ids": [],
        "notes": "",
        "core_work": args.core,
    }
    path = args.root.resolve() / "logs" / "ai_usage.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    print(json.dumps({"logged": True, "timestamp": record["timestamp"], "human_review_status": record["human_review_status"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

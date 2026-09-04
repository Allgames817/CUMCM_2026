from __future__ import annotations

import argparse
import hashlib
import json
import uuid
from pathlib import Path

from project_lib import ROOT, now_iso


STATUSES = ("pending", "verified", "rejected")
CATEGORIES = (
    "CORE_ANALYSIS",
    "CODE_ASSISTANCE",
    "LANGUAGE_EDITING",
    "LITERATURE_SEARCH",
    "VISUALIZATION",
    "OTHER",
    "problem_understanding",
    "model_brainstorming",
    "mathematical_derivation",
    "coding",
    "debugging",
    "data_analysis",
    "algorithm_design",
    "result_interpretation",
    "visualization",
    "paper_structure",
    "language_polishing",
    "literature_search",
    "audit",
    "formatting",
)
CORE_CATEGORIES = {
    "CORE_ANALYSIS", "model_brainstorming", "mathematical_derivation",
    "data_analysis", "algorithm_design", "result_interpretation",
}
MODEL_CONFIRMED = "CONFIRMED"
MODEL_NEEDS_CONFIRMATION = "NEEDS_MANUAL_CONFIRMATION"


def csv_list(value: str) -> list[str]:
    return [item.strip().replace("\\", "/") for item in value.split(",") if item.strip()]


def prompt_sha256(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Append one auditable AI-use record.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--tool", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--provider", default="UNKNOWN")
    parser.add_argument("--model-version", default="UNKNOWN")
    parser.add_argument("--skill", required=True)
    parser.add_argument("--purpose", required=True)
    parser.add_argument("--stage", required=True)
    parser.add_argument("--category", choices=CATEGORIES, default="OTHER")
    parser.add_argument("--prompt", "--prompt-text", dest="prompt")
    parser.add_argument("--prompt-excerpt", default="")
    parser.add_argument("--prompt-summary", required=True)
    parser.add_argument("--output-summary", required=True)
    parser.add_argument("--files-read", default="")
    parser.add_argument("--files-modified", default="")
    parser.add_argument("--ai-suggestion", required=True)
    parser.add_argument("--suggestion-type", default="OTHER")
    parser.add_argument("--adopted", choices=("yes", "no", "partial"), required=True)
    parser.add_argument("--unadopted-suggestions", default="")
    parser.add_argument("--human-modification", required=True)
    parser.add_argument("--verification-method", required=True)
    parser.add_argument("--verification-evidence", default="")
    parser.add_argument("--human-review-status", choices=STATUSES, default="pending")
    parser.add_argument("--reviewer", default="")
    parser.add_argument("--notes", default="")
    parser.add_argument(
        "--core",
        action="store_true",
        help="Backward-compatible alias that forces category=CORE_ANALYSIS",
    )
    args = parser.parse_args()

    category = "CORE_ANALYSIS" if args.core else args.category
    core_work = category in CORE_CATEGORIES
    prompt = args.prompt if args.prompt is not None else args.prompt_summary
    model_unknown = (
        args.model.strip().upper() == "UNKNOWN"
        or args.model_version.strip().upper() == "UNKNOWN"
    )
    record = {
        "schema_version": 2,
        "id": f"AI-{uuid.uuid4().hex[:12]}",
        "timestamp": now_iso(),
        "tool": args.tool,
        "provider": args.provider,
        "model": args.model,
        "model_version": args.model_version,
        "version_if_known": args.model_version,
        "model_confirmation_status": MODEL_NEEDS_CONFIRMATION if model_unknown else MODEL_CONFIRMED,
        "skill": args.skill,
        "purpose": args.purpose,
        "stage": args.stage,
        "category": category,
        "prompt_category": category,
        "prompt_summary": args.prompt_summary,
        "prompt_excerpt": args.prompt_excerpt or prompt[:500],
        "prompt_sha256": prompt_sha256(prompt),
        "prompt_hash_source": "prompt" if args.prompt is not None else "prompt_summary",
        "output_summary": args.output_summary,
        "files_read": csv_list(args.files_read),
        "files_modified": csv_list(args.files_modified),
        "input_files": csv_list(args.files_read),
        "output_files": csv_list(args.files_modified),
        "ai_suggestion": args.ai_suggestion,
        "suggestion_type": args.suggestion_type,
        "adopted": {"yes": True, "no": False, "partial": "partial"}[args.adopted],
        "unadopted_suggestions": csv_list(args.unadopted_suggestions),
        "human_modification": args.human_modification,
        "verification_method": args.verification_method,
        "verification_evidence": csv_list(args.verification_evidence),
        "human_review_status": args.human_review_status,
        "reviewer": args.reviewer,
        "notes": args.notes,
        "core_work": core_work,
    }
    path = args.root.resolve() / "logs" / "ai_usage.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    print(json.dumps({
        "logged": True,
        "timestamp": record["timestamp"],
        "category": record["category"],
        "human_review_status": record["human_review_status"],
        "model_confirmation_status": record["model_confirmation_status"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

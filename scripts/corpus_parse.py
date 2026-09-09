#!/usr/bin/env python3
"""Parse raw corpus PDFs into role-aware structured artifacts.

OCR is opt-in and never modifies original PDFs under corpus/.

Examples:
  python scripts/corpus_parse.py
  python scripts/corpus_parse.py --ocr --only-failed
  python scripts/corpus_parse.py --ocr --source-id TB-JIANG --max-pages 5
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from corpus.pipeline import parse_all  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--source-type", choices=("textbook", "paper"), default=None)
    parser.add_argument("--source-id", action="append", default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument(
        "--ocr",
        action="store_true",
        help="Enable Tesseract OCR fallback for scanned / empty-text pages",
    )
    parser.add_argument(
        "--only-failed",
        action="store_true",
        help="Only re-parse sources currently marked failed (or OCR-recommended)",
    )
    parser.add_argument("--ocr-dpi", type=int, default=250)
    parser.add_argument("--ocr-lang", default="chi_sim+eng")
    parser.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help="Limit OCR/native page processing (pilot / resume testing)",
    )
    args = parser.parse_args()

    if args.only_failed and not args.ocr:
        print(
            "Note: --only-failed without --ocr will re-run native extract only.",
            flush=True,
        )

    ids = set(args.source_id) if args.source_id else None
    records = parse_all(
        args.root,
        source_type=args.source_type,
        source_ids=ids,
        limit=args.limit,
        ocr=args.ocr,
        only_failed=args.only_failed,
        ocr_dpi=args.ocr_dpi,
        ocr_language=args.ocr_lang,
        max_pages=args.max_pages,
    )
    ok = sum(1 for r in records if r["parse_status"] == "success")
    partial = sum(1 for r in records if r["parse_status"] == "partial")
    failed = sum(1 for r in records if r["parse_status"] == "failed")
    ocr_n = sum(1 for r in records if r.get("ocr_used"))
    print(
        f"Done. parsed={len(records)} success={ok} partial={partial} "
        f"failed={failed} ocr_used={ocr_n}"
    )
    print("Registry: knowledge/corpus/registry/corpus_manifest.jsonl")
    print("Quality:  knowledge/corpus/registry/parse_quality_report.json")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

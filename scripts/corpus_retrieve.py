#!/usr/bin/env python3
"""Role-separated corpus retrieval entry points.

Modes:
  modeling  — textbooks (modeling_reference)
  paper     — competition papers (paper_reference)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from corpus.retrieve import format_hits, retrieve_modeling, retrieve_paper, safe_print  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument(
        "mode",
        choices=("modeling", "paper", "textbook", "papers"),
        help="modeling|textbook = textbooks; paper|papers = competition papers",
    )
    parser.add_argument("query", help="Natural-language or keyword query")
    parser.add_argument("--top-k", type=int, default=8)
    parser.add_argument("--section", default=None, help="Prefer this section name")
    parser.add_argument("--family", default=None, help="problem_family or textbook subject filter")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of text")
    args = parser.parse_args()

    mode = args.mode
    if mode in ("modeling", "textbook"):
        hits = retrieve_modeling(
            args.query,
            root=args.root,
            top_k=args.top_k,
            section_filter=args.section,
            subject_filter=args.family,
        )
        label = "modeling_reference"
    else:
        hits = retrieve_paper(
            args.query,
            root=args.root,
            top_k=args.top_k,
            section_filter=args.section,
            family_filter=args.family,
        )
        label = "paper_reference"

    if args.json:
        payload = [
            {
                "source_id": h.source_id,
                "source_type": h.source_type,
                "role": h.role,
                "title": h.title,
                "page": h.page,
                "chapter": h.chapter,
                "section": h.section,
                "subsection": h.subsection,
                "score": h.score,
                "excerpt": h.excerpt,
                "raw_path": h.raw_path,
                "elements": h.elements,
            }
            for h in hits
        ]
        print(json.dumps({"mode": label, "query": args.query, "hits": payload}, ensure_ascii=False, indent=2))
    else:
        safe_print(format_hits(hits, mode=label))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# Retrieval and ingestion contract

Registry: [source registry](../../../../knowledge/sources/source_registry.json).
Machine schemas: [top-level schemas](../../../../schemas). Knowledge supplements:
[knowledge/schemas](../../../../knowledge/schemas). Use `UNKNOWN` when a value
is relevant but unverified; use `NOT_APPLICABLE` when a contest-only field
cannot apply. Never invent metadata.

## CURATION_MODE

No approved contest problem is required.

```text
SOURCE → provenance → selective extraction → abstraction → normalization
→ human review → canonical knowledge asset
```

1. Register sources with `python scripts/knowledge.py ingest-source FILE`.
2. Extract only what the source supports. Attach source anchors.
3. Ingest `theory_card`, `paper_pattern`, `reviewer_case`, or `mistake` with
   `python scripts/knowledge.py ingest-card TYPE FILE`.
4. Validate the tree with `python scripts/knowledge.py validate`.
5. Do not publish `high` confidence, `OFFICIAL_CRITERION`, award claims, or
   central Theory Cards without human `verified` status.

See [ingestion lifecycle](../../../../knowledge/ingestion/lifecycle.md),
[dedup](../../../../knowledge/ingestion/dedup.md),
[confidence](../../../../knowledge/ingestion/confidence.md), and
[human review](../../../../knowledge/ingestion/human_review.md).

## RETRIEVAL_MODE

Required upstream context: problem specification → mechanism → constraints →
data characteristics → mathematical structure. Then retrieve.

```text
python scripts/knowledge.py retrieve --mechanism TEXT --structure TEXT
  [--constraints TEXT] [--data TEXT] [--kind TYPE]
  [--stage STAGE] [--dimension DIM] [--problem-type TYPE]
```

Ranking signals: `mechanism_match`, `assumption_match`, `problem_type_match`,
`data_match`, `validation_match`, `boundary_match`, `computational_match`,
`source_authority`, `confidence`, `human_review_status`. Keyword overlap may
adjust a score only after a structured signal is positive.

Unverified cards and `usage` in `DEMO` / `SYNTHETIC` /
`NOT_FOR_COMPETITION_USE` are excluded from the production index.

### Model-design retrieval

problem specification → mechanism → constraints → data → mathematical
structure → Theory Cards → candidate fit → baseline / main / backup.
Mathematical selection stays with model design.

### Paper-architecture retrieval

claim / evidence need → manuscript stage → evidence type → Paper Patterns →
structure and figure/table role → bind to the current evidence graph.
Do not copy historical prose or numbers.

### Reviewer retrieval

paper artifact → reviewer dimension → expected evidence → Reviewer Cases →
diagnose → rank repair → route remediation → verify. Correctness or
reproducibility defects go to `cumcm-audit-debug`.

Save `knowledge/retrieval_record.json`: question, mechanism, structure,
considered/accepted/rejected card IDs, reasons, and decision IDs. If no cards
exist, record the gap.

Theory: textbooks, monographs, official software documentation, credible
academic sources. Patterns: abstract structure, not distinctive sentences.
Cases: label `OFFICIAL_CRITERION`, `DERIVED_REVIEW_HEURISTIC`, or
`INTERNAL_HEURISTIC`. The stored field is `criterion_class`. Unknown penalties
remain `UNKNOWN`. Legacy catalog notes stay internal orientation until
independently sourced and reviewed.

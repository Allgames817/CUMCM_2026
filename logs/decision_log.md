# Decision log

Use one append-only section per material decision.

## Template

- **Decision ID:** D-000
- **Date:** YYYY-MM-DDTHH:MM:SS+08:00
- **Subproblem:** QN or GLOBAL
- **Decision:**
- **Alternatives:**
- **Reason:**
- **Evidence:** file paths, experiment IDs, or issue IDs
- **Affected files:**
- **Reversible?:** yes/no and rollback condition
- **Status:** proposed/adopted/reversed/superseded

Paper, model, experiment, and audit artifacts must cite the relevant Decision IDs.

## D-CORPUS-V1-PARSE

- **Decision ID:** D-CORPUS-V1-PARSE
- **Date:** 2026-09-09T22:45:19+08:00
- **Subproblem:** GLOBAL
- **Decision:** Add role-aware corpus parse/retrieval preparation (textbooks=modeling_reference, papers=paper_reference) without generating knowledge cards.
- **Alternatives:** Single mixed index; mass card generation; OCR+vector DB in V1.
- **Reason:** Preserve role separation and PDF provenance; keep Corpus V1 minimal and searchable.
- **Evidence:** knowledge/CORPUS_V1_PARSE_REPORT.md; registry manifest; retrieval tests 10/10.
- **Affected files:** src/corpus/; scripts/corpus_*.py; knowledge/corpus/parsed/; knowledge/corpus/registry/
- **Reversible?:** yes — delete derived parsed/registry artifacts; raw corpus/ untouched
- **Status:** adopted

## D-CORPUS-V1-OCR

- **Decision ID:** D-CORPUS-V1-OCR
- **Date:** 2026-09-10T01:20:39+08:00
- **Subproblem:** GLOBAL
- **Decision:** Opt-in Tesseract OCR fallback for scanned corpus PDFs; derived text only.
- **Alternatives:** No OCR; heavy PaddleOCR; mutate raw PDFs.
- **Reason:** Make all textbooks/papers searchable while keeping corpus/ immutable.
- **Evidence:** CORPUS_V1_PARSE_REPORT.md; 28 OCR sources; retrieval tests 12/12.
- **Affected files:** src/corpus/ocr.py; scripts/corpus_parse.py; knowledge/corpus/parsed/
- **Reversible?:** yes — delete ocr_cache and re-parse without --ocr
- **Status:** adopted

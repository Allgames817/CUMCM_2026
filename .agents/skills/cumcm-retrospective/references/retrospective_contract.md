# Retrospective output contract

- `postmortem.md`: outcome, evidence, what worked, what failed, root causes, counterfactuals, prioritized actions.
- `timeline_analysis.md`: stage start/end, active/wait time, rework cause, bottleneck, and evidence source.
- `mistake_library.md`: mistake ID, symptom, root cause, detection, prevention, reusable test, severity, occurrence count.
- `reusable_assets.md`: asset, source/provenance, generalized use, validation performed, limitations, destination, review owner.

Every material statement cites a log record, decision ID, commit, experiment ID, issue ID, or frozen submission artifact. Label unsupported hindsight as speculation.

Promote reviewed assets in CURATION_MODE with `python scripts/knowledge.py ingest-source` then `ingest-card`, then `validate`. Theory Cards, Paper Patterns, Reviewer Cases, and mistakes must resolve to `knowledge/sources/source_registry.json`. Do not invent textbook excerpts or official rubrics during promotion.

# Orchestration contract

See [workflow](../../../../workflow/WORKFLOW.md),
[stage gates](../../../../workflow/stage_gates.json), and
[human review schema](../../../../schemas/human_review.schema.json).

Set timezone-aware competition_start and competition_deadline explicitly with
`scripts/competition_clock.py configure`; no official timestamps are assumed.
Status computes elapsed/remaining time dynamically. The 72-hour schedule is a
default strategy scaled to the configured duration, not a rigid official plan.

NORMAL: evidence-led exploration. TIME_PRESSURE: narrow to high-value missing
evidence and stable models. FINAL_LOCKDOWN: no unnecessary model replacement,
large refactor, cosmetic chart proliferation or unsupported new claims. Fix P0
then key P1; preserve rerun paths, verify final package and disclosure.

Human subjects: problem_interpretation, modeling_assumptions, model_selection
(especially ambiguous comparisons), external_data (if used), headline_results,
innovation_claim (if made), reviewer_priorities, official_rules, ai_disclosure,
submission_freeze. Record approvals with reviewer, timestamp and evidence hashes
in `workflow/human_reviews.json`. AI cannot sign for a person.

Every phase advance requires an evidence-backed stage review in addition to
automated gates. Model/result changes require `scripts/check_evidence.py
--changed ID --invalidate`; rerender/recompute and explicitly clear reviewed
invalidations before advancing. Freeze hashes the configured submission files;
retrospective checks that manifest and works only outside the frozen package.

---
name: cumcm-reviewer
description: Evaluate CUMCM submission strength and prioritize substantive improvements using sourced criteria, separately from correctness auditing.
---

# CUMCM Reviewer

Ask how strong the submission is and what evidence prevents a stronger award-tier
assessment. Do not predict a guaranteed award or invent an official score.
Use [references/review_contract.md](references/review_contract.md), actual draft,
registries and relevant retrieved Reviewer Cases.

Write `review/reviewer_report.md`, `review/scorecard.json` and
`review/improvement_queue.md`. `scripts/review_report.py` validates findings and
renders a review from supplied judgments; it never invents evaluator judgments.

Rank the top three substantive repairs, their expected value, evidence, cost,
destination skill and verification. Identify cosmetic improvements, unnecessary
model complexity, descriptive sections, unsupported claims and figures that
do not support a decision. Human review sets final remediation priorities.

Route correctness risks immediately to [audit-debug](../cumcm-audit-debug/SKILL.md).
Re-run this review after major repairs. Audit remains the independent correctness
and reproducibility gate; this skill evaluates quality and persuasiveness.

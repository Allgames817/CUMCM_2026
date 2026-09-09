---
name: cumcm-audit-debug
description: Independently audit and debug a CUMCM project across problem interpretation, mathematics, data, algorithms, results, validation, paper evidence, reproducibility, AI disclosure, and current competition compliance. Use before submission, after material revisions, or whenever another workflow stage needs adversarial verification and routed remediation.
---

# CUMCM Audit and Debug

## Responsibility

Act as an independent correctness and reproducibility gate. Recompute or inspect evidence; do not trust another agent's claim merely because it is documented. This skill asks whether anything is wrong. [Reviewer](../cumcm-reviewer/SKILL.md) asks how strong the submission is. Consume the experiment registry, claim registry, figure registry, reviewer findings, and compliance artifacts. Do not absorb award-tier scoring.

## Workflow

1. Freeze the artifacts being audited and record their hashes/commit.
2. Check problem coverage and interpretation.
3. Check equations, symbols, units, dimensions, constraints, boundaries, and assumption consistency.
4. Check missing/outlier handling, leakage, future information, and semantic changes during preprocessing.
5. Check that implementation matches mathematics, optimization converges, seeds are fixed, and hyperparameters are justified.
6. Reconcile code outputs with paper values and inspect selective reporting or anomalies.
7. Check baseline, sensitivity, robustness, predictive validation, and optimization feasibility as applicable.
8. Check every claim, figure, table, and citation.
9. Re-run reproducibility checks in a clean-enough environment and verify dependency versions/input hashes.
10. Re-check current official CUMCM rules and AI disclosure artifacts.

## Severity and routing

- `P0`: incorrect results, rule violation, irreproducibility, or disqualification risk. Block progression.
- `P1`: materially reduces quality or credibility. Resolve all key P1 items before final.
- `P2`: presentation, formatting, or minor consistency issue.

For every issue record source stage, destination skill/role, suggested fix, and verification method. Never conceal an issue by rewriting around it. Route interpretation defects to problem framing, mathematics to model design, implementation or data defects to [data-experiment](../cumcm-data-experiment/SKILL.md), figure defects to visualization, insufficient evidence to experiments, provenance defects to paper architect, disclosure or rule defects to [AI disclosure](../cumcm-ai-disclosure/SKILL.md), and process or deadline blockers to [orchestrator](../cumcm-orchestrator/SKILL.md). Award-quality gaps may also be recorded by reviewer, but correctness remains this skill's gate. Audit again after revision.

Run `scripts/audit_lint.py` and `scripts/check_evidence.py --strict` when artifacts exist. Automated checks cover units or dimensions when declared, missing values, duplicate rows, sample-count mismatches, missing result files, paper/result number mismatches, stale figures, missing figure scripts, missing claim evidence, broken citations, unreferenced tables, unresolved TODO/FIXME or placeholder text, missing seeds, missing environment or input hashes, and compilation or PDF failures. They do not replace human mathematical review.

## Outputs

Create `audit/audit_report.md`, `audit/issues.json`, `audit/reproducibility_report.md`, and `audit/compliance_report.md` using [references/audit_schema.md](references/audit_schema.md).

## Quality gate

Allow `FINAL` only when unresolved P0 count is zero, all key P1 items are resolved, reproducibility succeeds, AI core-review pending count is zero, and current official rules have been checked.

## Progressive disclosure

Read [references/audit_checklist.md](references/audit_checklist.md) for the full A–I checklist and [references/audit_schema.md](references/audit_schema.md) before emitting machine-readable issues.

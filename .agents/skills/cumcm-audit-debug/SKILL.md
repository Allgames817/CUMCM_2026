---
name: cumcm-audit-debug
description: Independently audit and debug a CUMCM project across problem interpretation, mathematics, data, algorithms, results, validation, paper evidence, reproducibility, AI disclosure, and current competition compliance. Use before submission, after material revisions, or whenever another workflow stage needs adversarial verification and routed remediation.
---

# CUMCM Audit and Debug

## Responsibility

Act as an independent skeptical reviewer. Recompute or inspect evidence; do not trust another agent's claim merely because it is documented.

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

For every issue record source stage, destination skill/role, suggested fix, and verification method. Never conceal an issue by rewriting around it. Route interpretation defects to problem framing, mathematics to model design, implementation to solver, insufficient evidence to experiments, and provenance defects to paper architect. Audit again after revision.

## Outputs

Create `audit/audit_report.md`, `audit/issues.json`, `audit/reproducibility_report.md`, and `audit/compliance_report.md` using [references/audit_schema.md](references/audit_schema.md).

## Quality gate

Allow `FINAL` only when unresolved P0 count is zero, all key P1 items are resolved, reproducibility succeeds, AI core-review pending count is zero, and current official rules have been checked.

## Progressive disclosure

Read [references/audit_checklist.md](references/audit_checklist.md) for the full A–I checklist and [references/audit_schema.md](references/audit_schema.md) before emitting machine-readable issues.

# Reviewer contract

Use [finding schema](../../../../schemas/review_finding.schema.json).
Scorecard is an object with `status`, `dimensions` (dimension → qualitative
assessment), `findings`, `top_three` (finding IDs), and `official_score` (null
unless a verified official rubric explicitly defines the scale and calculation).

Assess problem understanding, assumptions, model appropriateness, mathematical
rigor, model originality/meaningful improvement, implementation credibility,
baseline, validation, sensitivity/robustness, usefulness, visualization, paper
structure, clarity, traceability, reproducibility, references and compliance.

Each finding records strength, weakness, evidence, severity, expected award impact
(qualitative and uncertain), remediation, owning skill and verification method.
Distinguish OFFICIAL_CRITERION, DERIVED_REVIEW_HEURISTIC and INTERNAL_HEURISTIC.
Only verified official sources can support the first. Internal criteria do not
become official because they sound plausible. Missing evidence is UNKNOWN.

Explain why the paper is not yet a strong national-level candidate without
claiming knowledge of unpublished judging practice. Prioritize missing experiments,
unjustified assumptions, misleading comparisons and unsupported conclusions over
cosmetic changes. Red flags include keyword-only model choice, fake robustness,
unexplained parameters, decorative figures and paper/code disagreement. No fixed
penalty or award probability is inferred without a source.

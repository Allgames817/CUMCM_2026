# Model-design output contract

## Candidate matrix

For baseline/main/backup record: model ID, mechanism, mathematical assumptions, data requirements, interpretability, theoretical fit, implementation complexity, computational cost, stability, applicability boundary, strengths, weaknesses, risks, decision, reason, decision ID, and required experiment.

## Model document

Use sections: purpose; linked subproblem; assumptions; variables/units; formulation; derivation; parameters and estimation; constraints; algorithm/pseudocode; convergence/stopping; complexity; boundary conditions; limitations; validation; reproducibility command; decision IDs.

## Theory-card use

Record retrieved card IDs, rejected cards, and why a family was kept or discarded. A missing Theory Card is a knowledge gap, not permission to invent textbook content. Selection still requires the candidate matrix below.

## Experiment plan

For every claim specify experiment ID, hypothesis, baseline, treatment, data split, leakage controls, seed plan, parameter range, metric and direction, acceptance criterion, outputs, planned figure/table, and failure interpretation. Execution and result registration belong to `cumcm-data-experiment`.

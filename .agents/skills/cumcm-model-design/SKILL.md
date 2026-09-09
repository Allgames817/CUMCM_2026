---
name: cumcm-model-design
description: Design defensible mathematical models after CUMCM problem framing. Use when comparing baseline, main, and backup models; deriving equations and constraints; planning parameter estimation and validation; selecting algorithms from mechanisms rather than keywords; or repairing audited mathematical/model-design defects.
---

# CUMCM Model Design

## Responsibility

Translate the approved problem specification into testable models. Do not present an unvalidated model label as innovation.

## Inputs

Require `problem/problem_spec.md`, variables, data requirements, risks, and relevant data profiling. Stop if framing is incomplete enough to change the model class. Retrieve relevant Theory Cards through [knowledge retrieval](../cumcm-knowledge-retrieval/SKILL.md). Cards justify why a family may fit; they are not a keyword-to-algorithm dictionary. Mathematical selection remains this skill's responsibility.

## Workflow

1. Start from the real mechanism, map it to mathematical structure, then select a model family and solver.
2. For every subproblem, compare at least a baseline, main model, and backup model.
3. Build the candidate matrix: assumptions, data needs, interpretability, theoretical fit, implementation complexity, cost, stability, boundaries, strengths, weaknesses, risks, and keep/reject reason.
4. For each selected model, specify assumptions, variables, equations, derivation, parameters, estimation, constraints, solver, cost/complexity, boundary conditions, limitations, and validation.
5. Plan a baseline comparison, parameter scan, sensitivity, robustness, error analysis, and ablation. Add Monte Carlo, cross-validation, or extrapolation tests only when applicable.
6. Link every proposed conclusion to a measurable result that code can reproduce.
7. Record the selection in `logs/decision_log.md` with evidence and alternatives.

## Decision rules

- Prefer the simplest model that preserves the important mechanism and meets the evidence standard.
- Reject candidates whose assumptions contradict `problem/problem_spec.md` or whose required data do not exist.
- Do not stack models for appearance.
- Do not claim superiority before executing the comparison.
- Return to problem framing for interpretation defects; return to this skill for equations, units, constraints, assumptions, or model-choice defects.

## Outputs

Create `models/qN_model.md`, `models/model_selection_matrix.md`, and `experiments/experiment_plan.md` using [references/model_design_contract.md](references/model_design_contract.md). Route approved executable specifications to [data-experiment](../cumcm-data-experiment/SKILL.md). Do not treat an unrun comparison as a result.

## Quality gate

Require an executable mathematical specification, dimensional consistency, explicit boundaries, an honest baseline, measurable validation criteria, and a traceable selection decision.

## Progressive disclosure

Read only the relevant file under [references/model_catalog](references/model_catalog) for the candidate family. Read [references/model_design_contract.md](references/model_design_contract.md) before writing outputs.

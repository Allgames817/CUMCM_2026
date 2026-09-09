---
name: cumcm-paper-architect
description: Architect a CUMCM paper as a traceable evidence graph. Use when results are stable enough to plan claims, sections, figures, tables, citations, and result-to-code provenance; when detecting paper artifacts affected by a model/result change; or when repairing evidence-chain audit findings.
---

# CUMCM Paper Architect

## Responsibility

Build the paper's claim-to-evidence structure before full prose. Treat the paper as an evidence graph, not a free-standing essay.

## Inputs

Require framed subproblems, selected models, executed results, experiment records, figures/tables, and decision IDs. Do not write an assertive abstract while core results remain unstable. Consume Paper Patterns from [knowledge retrieval](../cumcm-knowledge-retrieval/SKILL.md) and registered figures from [visualization](../cumcm-visualization/SKILL.md). This skill remains owner of the manuscript evidence graph.

## Workflow

1. Register each key claim with a stable claim ID.
2. Link claim → evidence → figure/table → result file → code → model/equation → assumption → decision ID.
3. Design the outline: abstract, restatement, analysis, assumptions, notation, preprocessing, model, solution, results, sensitivity/robustness, evaluation, conclusion, references, rule-required AI disclosure / statement if applicable under the verified current rule map, appendices.
4. Create figure and table plans that answer specific questions and cite source data/scripts.
5. Prefer generated values from `results/` and graphics from `figures/`; never retype key values without a provenance entry.
6. On any model/result change, list affected claims, abstract values, prose, figures, tables, conclusions, and evaluation text.
7. Verify citations exist and actually support the associated statement.

## Decision rules

- Do not start full paper drafting until every core claim has sufficient evidence or is explicitly marked tentative.
- Generate the abstract only after the core models and headline results are stable.
- A visually attractive figure with no decision or evidence role should be removed.
- Return to [data-experiment](../cumcm-data-experiment/SKILL.md) for insufficient evidence, model design for invalid modeling, visualization for figure defects, or this skill for broken provenance.
- After a stable draft, send the package to [reviewer](../cumcm-reviewer/SKILL.md). Do not treat reviewer comments as a substitute for independent audit.

## Outputs

Create `paper/paper_outline.md`, `paper/evidence_graph.md`, `paper/claim_registry.csv`, `paper/figure_plan.md`, `paper/table_plan.md`, and maintain `paper/figure_registry.csv` and `paper/reference_registry.csv` using [references/evidence_contract.md](references/evidence_contract.md).

## Quality gate

Require every core claim and important number to resolve to existing evidence, all figures/tables to have sources and manuscript roles, and all model/result changes to have an impact analysis.

## Progressive disclosure

Read [references/evidence_contract.md](references/evidence_contract.md) to create registries. Read [visualization guidelines](../../../references/visualization_guidelines.md) and the visualization skill before finalizing manuscript figures. Use `scripts/check_evidence.py` after any model or result change.

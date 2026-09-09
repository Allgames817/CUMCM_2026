---
name: cumcm-problem-framing
description: Frame a CUMCM mathematical modeling problem before algorithm selection. Use when reading a contest problem PDF/text, attachments, data notes, or constraints; decomposing subproblems; defining inputs, outputs, variables, assumptions, objectives, and dependencies; or repairing an audit finding that the team answered the wrong question.
---

# CUMCM Problem Framing

## Responsibility

Convert the supplied problem and attachments into an auditable mathematical specification. Do not select or implement an algorithm in this stage.

## Inputs

Read the problem statement, all attachments, data descriptions, and current official constraints. Preserve source locations and hashes when available.

## Workflow

1. Split the original text question by question without paraphrasing away conditions.
2. For every subproblem, record requested output, inputs, knowns, unknowns, parameters, constraints, objectives, and data needs.
3. Build a symbol table with definitions, types, units, domains, indices, and source.
4. Classify each subproblem as prediction, optimization, evaluation, classification, clustering, graph, operations research, time series, differential equation, statistical inference, mechanistic modeling, simulation, multi-objective, or hybrid.
5. Build a dependency DAG and identify shared data or intermediate results.
6. Separate `FACT`, `ASSUMPTION`, and `AI_SUGGESTION`; assign IDs to assumptions.
7. Identify hidden conditions, ambiguity, possible alternative readings, and high-risk interpretations.
8. Check coverage against the original wording line by line.

## Decision rules

- Never invent a missing condition. Mark it `UNKNOWN` and state how each plausible interpretation changes the task.
- Prefer literal problem evidence over common contest conventions.
- Stop and report missing/unreadable attachments when they prevent a defensible specification.
- Return to this skill when an audit shows question mismatch, omitted subproblems, or an unsupported interpretation.

## Routing

After the framing gate passes, send the approved mechanism and mathematical structure to [knowledge retrieval](../cumcm-knowledge-retrieval/SKILL.md), then [model design](../cumcm-model-design/SKILL.md). Do not select or implement an algorithm here. Human review is required for the final problem interpretation. Process and deadline questions go to [orchestrator](../cumcm-orchestrator/SKILL.md).

## Outputs

Create or update:

- `problem/problem_spec.md` (single source of truth)
- `problem/variables.md`
- `problem/subproblem_graph.md`
- `problem/data_requirements.md`
- `problem/risk_register.md`

Use the schemas in [references/output_contract.md](references/output_contract.md). Advance state only when the quality gate passes.

## Quality gate

Require full subproblem coverage, explicit units/domains, a valid dependency DAG, fact/assumption separation, source anchors, and no unresolved high-risk ambiguity hidden as fact.

## Progressive disclosure

Read [references/framing_checklist.md](references/framing_checklist.md) when auditing line-by-line coverage or classifying risks. Read [references/output_contract.md](references/output_contract.md) before writing artifacts.

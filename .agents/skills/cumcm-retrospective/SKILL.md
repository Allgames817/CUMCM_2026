---
name: cumcm-retrospective
description: Run a post-contest CUMCM retrospective and convert evidence-backed lessons into reusable knowledge, prompts, visual patterns, model notes, mistake records, and code templates. Use after submission or when closing a completed competition workflow; never use it to overwrite the frozen submission record.
---

# CUMCM Retrospective

## Responsibility

Explain what worked, failed, consumed time, or should be reused—using the actual timeline, decisions, experiment logs, audits, and submitted artifacts.

## Workflow

1. Freeze the submission manifest and do not rewrite historical logs.
2. Reconstruct the timeline and time spent by stage.
3. Evaluate problem choice, interpretation drift, rejected candidates, final model success/failure, useful and wasted experiments, and informative/uninformative figures.
4. Identify reusable code and recurring mistakes.
5. Review AI misjudgments, effective/ineffective prompts, human corrections, and verification outcomes.
6. Separate evidence-backed lessons from hindsight speculation.
7. Extract reusable assets only after removing problem-specific data, unsupported claims, secrets, and identity information.
8. Assign owners or triggers to improvements for the next contest.

## Decision rules

- Never change an unfavorable result to make the retrospective cleaner.
- Cite log entries, decision IDs, commits, or files for every important lesson.
- Preserve provenance when promoting an asset into `knowledge/` with `scripts/knowledge.py` after human review. This skill remains the primary promotion path into the knowledge base.
- Keep submission artifacts immutable; improvements belong in new knowledge assets. Never overwrite a frozen submission record.

## Outputs

Create `retrospective/postmortem.md`, `retrospective/timeline_analysis.md`, `retrospective/mistake_library.md`, and `retrospective/reusable_assets.md`. Promote reviewed assets into `knowledge/models/`, `knowledge/mistakes/`, `knowledge/visualization/`, `knowledge/paper_patterns/`, `knowledge/prompts/`, or `knowledge/code_templates/` using [references/retrospective_contract.md](references/retrospective_contract.md).

## Quality gate

Require traceable evidence, explicit counterfactuals, reusable-asset provenance, no submission mutation, and a short prioritized improvement list.

## Progressive disclosure

Read [references/retrospective_questions.md](references/retrospective_questions.md) during analysis and [references/retrospective_contract.md](references/retrospective_contract.md) before writing outputs.

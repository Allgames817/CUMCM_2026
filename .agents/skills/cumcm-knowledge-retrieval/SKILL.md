---
name: cumcm-knowledge-retrieval
description: Retrieve and ingest source-backed theory, presentation patterns and reviewer cases for a framed CUMCM problem, without transplanting historical solutions.
---

# CUMCM Knowledge Retrieval

This skill owns both knowledge operating modes. It does not select models,
write the paper, or invent official criteria.

## CURATION_MODE

Use when building reusable knowledge before a specific contest problem exists.
Typical inputs are textbooks, papers, official rubrics, software documentation,
and internal retrospectives. Register sources, extract only decision-changing
material, abstract it, normalize taxonomy, deduplicate, and wait for human
review. Historical solutions must not be transplanted as future answers.

## RETRIEVAL_MODE

Use only after problem framing has produced mechanism, constraints, data
characteristics, and mathematical structure. Rank Theory Cards, Paper Patterns,
or Reviewer Cases with those signals. An empty search is an honest outcome.
Keyword overlap is a weak clue, never the sole ranking signal.

Use [references/retrieval_contract.md](references/retrieval_contract.md).
Run `python scripts/knowledge.py validate` and the ingest/retrieve commands.
Never promote unreviewed or DEMO material as authority.

Theory Cards support WHY/WHEN/HOW/failure reasoning for
[model design](../cumcm-model-design/SKILL.md). Paper Patterns abstract
evidence presentation for [paper architecture](../cumcm-paper-architect/SKILL.md)
and [visualization](../cumcm-visualization/SKILL.md). Reviewer Cases support
attributed criteria for [reviewer](../cumcm-reviewer/SKILL.md). Correctness
risks exposed by a case go to [audit-debug](../cumcm-audit-debug/SKILL.md).
Verified asset promotion remains owned by
[retrospective](../cumcm-retrospective/SKILL.md).

# CUMCM 2026 Project Rules

These rules apply to the entire repository. A more specific `AGENTS.md`, if added later, may tighten but never weaken them.

1. Never fabricate data.
2. Never fabricate references.
3. Never fabricate experimental results.
4. Never claim code ran unless it actually ran.
5. Never claim a model passed validation unless validation actually ran.
6. Separate problem facts, team assumptions, and AI suggestions.
7. Prefer simple, justified models over unnecessary model stacking.
8. Make every important result reproducible.
9. Trace every important paper claim to evidence.
10. Propagate model changes to results, figures, tables, conclusions, and the paper.
11. Log all AI-assisted core work in `logs/ai_usage.jsonl`.
12. Require human review before finalizing AI-assisted core analysis.
13. Current official CUMCM rules override local assumptions and cached references.
14. State explicitly when evidence is insufficient.
15. Never hide failures, unfavorable results, or discarded alternatives.
16. Optimize for mathematical correctness, evidence quality, reproducibility, and competition compliance—not only polished writing.

## Skill routing

Do not collapse specialist skills into this file. The orchestrator dispatches; it does not absorb domain methods.

| Stage | Owner |
|---|---|
| Problem framing | `cumcm-problem-framing` |
| Knowledge retrieval | `cumcm-knowledge-retrieval` |
| Model design | `cumcm-model-design` |
| Data / experiments | `cumcm-data-experiment` |
| Visualization | `cumcm-visualization` |
| Paper evidence graph | `cumcm-paper-architect` |
| Award-tier review | `cumcm-reviewer` |
| Correctness / reproducibility audit | `cumcm-audit-debug` |
| AI disclosure / current-rule mapping | `cumcm-ai-disclosure` |
| State, clock, repair priority | `cumcm-orchestrator` |
| Post-contest promotion | `cumcm-retrospective` |

## Repository conventions

- Treat `problem/problem_spec.md` as the single source of truth after problem framing.
- Store raw inputs read-only under `data/raw/`; derived data belongs in `data/processed/`.
- Put executable source in `src/`, experiment definitions in `experiments/`, numeric outputs in `results/`, and generated graphics in `figures/`.
- Do not place ad-hoc CSV, PNG, or temporary files in the repository root.
- Record major decisions in `logs/decision_log.md` and `logs/decisions.json`; record state in `workflow/state.json`.
- Use a fixed random seed and log input hashes, parameters, command, environment, metrics, and outputs for every important run.
- Do not advance to `FINAL` by editing state manually. Run `python scripts/final_gate.py --promote` and resolve every blocking failure.
- Never treat this repository's rule cache as proof of current compliance. Re-check the official competition website before the contest and again after the problem release.

## Hard safety rules

- Empty or missing AI logs cannot generate a disclosure or a no-AI declaration.
- Without a verified current official snapshot in `compliance/rules/current.json`, disclosure status is `BLOCKED_PENDING_RULE_VERIFICATION`.
- DEMO, SYNTHETIC, or `NOT_FOR_COMPETITION_USE` cards are never authority.
- A deadline never turns insufficient evidence into validation.
- High-risk decisions require human review: problem interpretation, key assumptions, ambiguous model selection, external data, headline results, innovation claims, reviewer priorities, official-rule interpretation, AI disclosure, and submission freeze.

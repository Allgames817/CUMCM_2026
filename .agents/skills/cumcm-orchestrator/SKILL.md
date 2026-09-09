---
name: cumcm-orchestrator
description: Coordinate CUMCM specialist stages, evidence gates, human review, a relative competition clock and deadline-aware repair priorities.
---

# CUMCM Orchestrator

Read `workflow/state.json`, task board, blockers, decisions and remaining time.
Dispatch specialists; do not absorb their domain methods. Read
[references/orchestration_contract.md](references/orchestration_contract.md).

Use `scripts/update_state.py` for gated transitions, `scripts/competition_clock.py`
for relative scheduling, `scripts/start_competition.py` for hashed intake,
`scripts/final_gate.py --promote` for FINAL, and `scripts/freeze_submission.py`
for FROZEN.
Failed gates name the destination skill. Backward repairs record issue IDs and
invalidate dependent artifacts before work resumes. Never bypass a failed gate
by rewriting the claim or manually changing state.

Classify tasks BLOCKING, HIGH_VALUE, OPTIONAL or ABANDON. In time pressure stop
low-value speculative exploration; prioritize P0, critical P1, reproducibility,
stable PDF and current-rule compliance. Humans review high-risk decisions and
final freeze. A deadline never turns insufficient evidence into validation.

# CUMCM workflow orchestrator

The orchestrator is a state machine and dispatcher. It does not replace specialist skills. Domain work stays in the eleven skills and in solver or experiment code.

```mermaid
stateDiagram-v2
  [*] --> INIT
  INIT --> PROBLEM_RECEIVED: hashed official sources
  PROBLEM_RECEIVED --> PROBLEM_FRAMED: framing gate
  PROBLEM_FRAMED --> MODEL_CANDIDATES_READY: model-design gate
  MODEL_CANDIDATES_READY --> BASELINE_READY: baseline recorded
  BASELINE_READY --> MAIN_MODEL_RUNNING: main or backup running
  MAIN_MODEL_RUNNING --> CORE_RESULTS_STABLE: declared outputs exist
  CORE_RESULTS_STABLE --> VALIDATION_READY: validation or explicit inapplicability
  VALIDATION_READY --> PAPER_ARCHITECTED: evidence graph complete
  PAPER_ARCHITECTED --> DRAFT_READY: draft synchronized
  DRAFT_READY --> REVIEWED: reviewer cycle
  REVIEWED --> AUDITED: independent audit
  AUDITED --> COMPLIANCE_READY: current-rule snapshot verified
  COMPLIANCE_READY --> FINAL: final_gate PASS
  FINAL --> FROZEN: package hashed
  FROZEN --> RETROSPECTIVE: postmortem only
  AUDITED --> REVISION: blocking issue
  REVISION --> AUDITED: fixes verified
  AUDITED --> PROBLEM_FRAMED: interpretation defect
  AUDITED --> MODEL_CANDIDATES_READY: mathematics defect
  AUDITED --> MAIN_MODEL_RUNNING: evidence insufficient
  AUDITED --> PAPER_ARCHITECTED: provenance defect
```

Old state names remain aliases: `MODEL_DESIGNED`, `BASELINE_RUNNING`, `EXPERIMENTING`, `RESULTS_STABLE`, `PAPER_STRUCTURED`, `PAPER_DRAFTED`, `AUDITING`.

## Operating protocol

1. Read `workflow/state.json`, `logs/decision_log.md`, `logs/task_board.md`, `logs/blockers.md`, and the relative clock. Do not rely on chat memory.
2. Dispatch the stage owner. Do not let the orchestrator write models, proofs, or paper claims.
3. Check the stage gate in `workflow/stage_gates.json` before transition.
4. Run `python scripts/update_state.py --to STATE --reason "..." --actor "..."`. Direct state edits are prohibited except the dedicated FINAL and FROZEN scripts.
5. When audit routes backward, record the issue ID, invalidate dependents with `python scripts/check_evidence.py --changed ID --invalidate`, fix, and re-audit.
6. Enter `FINAL` only through `python scripts/final_gate.py --promote`. Freeze with `python scripts/freeze_submission.py --actor "..."`.

## 72-hour relative clock

Do not assume official start or deadline. Configure both with `python scripts/competition_clock.py configure --start ... --deadline ...`. The default 72-hour bands are a scaled strategy, not a rigid official plan.

| Fraction of configured duration | Focus |
|---|---|
| 0–4 / 72 | read, choose, frame, hash attachments |
| 4–12 / 72 | EDA, baseline, candidate comparison |
| 12–30 / 72 | main model and core experiments |
| 30–42 / 72 | validation, robustness, sensitivity, repair |
| 42–56 / 72 | evidence graph, figures, tables, writing |
| 56–64 / 72 | reviewer cycle and missing experiments |
| 64–69 / 72 | audit, reproducibility, number reconciliation |
| 69–71 / 72 | compliance, disclosure, final PDF |
| 71–72 / 72 | freeze and buffer |

Modes: `NORMAL`, `TIME_PRESSURE`, `FINAL_LOCKDOWN`. In lockdown, fix P0 then key P1; do not replace models, start large refactors, proliferate cosmetic charts, or add unsupported claims.

Tasks are `BLOCKING`, `HIGH_VALUE`, `OPTIONAL`, or `ABANDON`.

## State ownership and gates

| State | Owner | Minimum gate |
|---|---|---|
| `INIT` | orchestrator | repository initialized |
| `PROBLEM_RECEIVED` | orchestrator | official sources hashed |
| `PROBLEM_FRAMED` | problem-framing | complete specification and human interpretation review |
| `MODEL_CANDIDATES_READY` | model-design | executable models and experiment plan |
| `BASELINE_READY` | data-experiment | baseline recorded |
| `MAIN_MODEL_RUNNING` | data-experiment | execution logged |
| `CORE_RESULTS_STABLE` | data-experiment | declared outputs exist |
| `VALIDATION_READY` | data-experiment | validation complete or explicitly inapplicable |
| `PAPER_ARCHITECTED` | paper-architect | core evidence graph complete |
| `DRAFT_READY` | paper-architect | draft synchronized with registries |
| `REVIEWED` | reviewer | scorecard and top-three queue |
| `AUDITED` | audit-debug | audit inputs frozen and no open P0 |
| `REVISION` | routed owner | blocking issues tracked |
| `COMPLIANCE_READY` | AI disclosure | verified current official snapshot |
| `FINAL` | final gate only | all blocking checks pass |
| `FROZEN` | orchestrator | submission hashes frozen |
| `RETROSPECTIVE` | retrospective | frozen package untouched |

`workflow/state.json` is the machine-readable current state. Its `history` is append-only; `invalidated_artifacts` records downstream outputs requiring regeneration.

## 74-hour contest overlay

The state machine remains the source of artifact maturity. `workflow/contest_clock.json` is a separate time-risk overlay initialized by `scripts/init_contest.py`; it never promotes workflow state.

- T+0–48h: baseline first, complete every question, then validate.
- T+48h: freeze model architecture except P0 repairs; shift effort to validation, paper, and audit.
- T+54h: freeze results except verified error corrections.
- T+68h: content freeze.
- T+70h: final audit.
- T+72h: submission freeze. Until T+74h only export, packaging, open-file tests, upload, and submission checks are allowed.

`scripts/contest_status.py` reports GREEN/YELLOW/RED schedule health and applies `workflow/rescue_plan.md`. Time pressure does not waive mathematical, evidence, AI-review, or compliance gates.

## Experiment value control

New experiments record a hypothesis, expected information gain, estimated runtime, and affected decision. After T+48h, low-value experiments are blocked by default. Three consecutive tuning attempts below the predeclared meaningful threshold stop further tuning; effort moves to validation, paper, and audit. Any override requires a recorded reason and does not itself validate the result.

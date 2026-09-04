# CUMCM workflow orchestrator

The orchestrator is a state machine and dispatcher, not a sixth modeling expert. Domain work remains in the five Skills and in solver/experiment code.

```mermaid
stateDiagram-v2
  [*] --> INIT
  INIT --> PROBLEM_FRAMED: problem framing gate
  PROBLEM_FRAMED --> MODEL_DESIGNED: model design gate
  MODEL_DESIGNED --> BASELINE_RUNNING: launch baseline
  BASELINE_RUNNING --> EXPERIMENTING: baseline recorded
  EXPERIMENTING --> RESULTS_STABLE: validation criteria met
  RESULTS_STABLE --> PAPER_STRUCTURED: evidence graph complete
  PAPER_STRUCTURED --> PAPER_DRAFTED: draft synchronized
  PAPER_DRAFTED --> AUDITING: freeze audit inputs
  AUDITING --> REVISION: blocking issue found
  REVISION --> AUDITING: fixes verified
  AUDITING --> FINAL: final_gate PASS
  FINAL --> RETROSPECTIVE: submission frozen
  AUDITING --> PROBLEM_FRAMED: interpretation defect
  AUDITING --> MODEL_DESIGNED: mathematics defect
  AUDITING --> BASELINE_RUNNING: solver defect
  AUDITING --> EXPERIMENTING: evidence insufficient
  AUDITING --> PAPER_STRUCTURED: provenance defect
```

## Operating protocol

1. Read `workflow/state.json` and `logs/decision_log.md`; do not rely on chat memory.
2. Dispatch the stage owner: problem framing, model design, solver (`src/`), experiments, paper architect, or audit/debug.
3. Check the stage's artifact gate before transition.
4. Run `python scripts/update_state.py --to STATE --reason "..." --actor "..."`. Direct state edits are prohibited.
5. When audit routes backward, record the issue ID and target stage, invalidate downstream artifacts, fix, and re-audit.
6. Enter `FINAL` only through `python scripts/final_gate.py --promote`.

## State ownership and gates

| State | Owner | Minimum gate |
|---|---|---|
| `INIT` | orchestrator | repository initialized |
| `PROBLEM_FRAMED` | problem-framing Skill | complete specification and risk register |
| `MODEL_DESIGNED` | model-design Skill | executable models and experiment plan |
| `BASELINE_RUNNING` | solver | baseline command launched/logged |
| `EXPERIMENTING` | experiments | baseline output exists |
| `RESULTS_STABLE` | experiments | predeclared validation/sensitivity complete |
| `PAPER_STRUCTURED` | paper-architect Skill | core evidence graph complete |
| `PAPER_DRAFTED` | writing role | draft synchronized with registries |
| `AUDITING` | audit-debug Skill | audit inputs frozen |
| `REVISION` | routed owner | blocking issues tracked |
| `FINAL` | final gate only | all blocking checks pass |
| `RETROSPECTIVE` | retrospective Skill | submission manifest frozen |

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

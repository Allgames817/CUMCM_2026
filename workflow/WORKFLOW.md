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

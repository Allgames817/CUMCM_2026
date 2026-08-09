# CUMCM 2026 Agent Workflow Deployment Report

Deployment date: 2026-08-10 (Asia/Shanghai)
Workspace: `F:\CUMCM_2026`
Bootstrap state: `INIT`
Bootstrap final gate: `FAIL` **by design**—no contest problem, experiments, final paper, AI-details PDF, or signed submission attestations exist yet.

## 1. Actual directory tree

```text
F:\CUMCM_2026
├─ .agents/skills/
│  ├─ cumcm-problem-framing/
│  ├─ cumcm-model-design/
│  │  └─ references/model_catalog/       # 16 selection cards
│  ├─ cumcm-paper-architect/
│  ├─ cumcm-audit-debug/
│  └─ cumcm-retrospective/
├─ problem/
├─ data/{raw,processed}/
├─ models/
├─ src/
├─ experiments/
├─ results/
├─ figures/
├─ paper/                                # claim/figure/reference registries
├─ references/                           # verified rule cache and visualization rules
├─ audit/                                # issues and generated gate reports
├─ logs/                                 # experiment, decision, and AI-use logs
├─ support_materials/
├─ retrospective/
├─ knowledge/{models,mistakes,visualization,paper_patterns,prompts,code_templates}/
├─ workflow/                              # state machine, gates, review/attestation state
├─ scripts/                               # 11 deterministic workflow tools
├─ tests/                                 # fixtures plus 10 fault-injection tests
├─ AGENTS.md
├─ requirements.txt
└─ environment.yml
```

The deployment contains 97 non-test-workspace files including this report, plus persistent `.gitkeep` sentinels for rerunnable isolated tests. Git was initialized locally; no commit, identity, or remote was created.

## 2. Five Skills and trigger conditions

| Skill | Trigger |
|---|---|
| `cumcm-problem-framing` | Read a problem/attachments, decompose questions, define mathematical objects, or repair wrong-question/omission findings before algorithm selection. |
| `cumcm-model-design` | Compare baseline/main/backup models, derive formulas/constraints, plan validation, or repair mathematical/model-choice defects after framing. |
| `cumcm-paper-architect` | Build claims, evidence chains, figures/tables/citations, or propagate stable result/model changes into the paper. |
| `cumcm-audit-debug` | Independently audit interpretation, math, data, code, results, validation, evidence, reproducibility, AI use, and current rules; route defects backward. |
| `cumcm-retrospective` | After submission, reconstruct the evidence-backed timeline and promote reviewed lessons/assets without rewriting the frozen submission. |

Each Skill has valid YAML frontmatter, concise procedural instructions, explicit inputs/outputs/gates/rollback rules, UI metadata, and progressively loaded references. Model-design includes cards for regression, time series, optimization, multi-objective, graphs, evaluation, classification, clustering, differential equations, simulation, Monte Carlo, queueing, Markov, spatial models, interpolation, and sensitivity.

## 3. Orchestrator workflow

The orchestrator in `workflow/WORKFLOW.md` is only a dispatcher/state machine:

`INIT → PROBLEM_FRAMED → MODEL_DESIGNED → BASELINE_RUNNING → EXPERIMENTING → RESULTS_STABLE → PAPER_STRUCTURED → PAPER_DRAFTED → AUDITING ↔ REVISION → FINAL → RETROSPECTIVE`

Audit can route backward to problem framing, model design, solver/baseline, experiments, or paper architecture. `FINAL` is not an allowed manual state transition; only `python scripts/final_gate.py --promote` can enter it after all checks pass.

## 4. State files

- `workflow/state.json`: current state, problem ID, subproblem statuses, active issues, invalidated downstream artifacts, and append-only transition history.
- `logs/decision_log.md`: stable Decision IDs, alternatives, reason, evidence, affected files, reversibility, and status.
- `workflow/final_gate_config.json`: support artifacts, final document list/size, official-review freshness, and gate behavior.
- `workflow/final_attestations.json`: signed, dated, evidence-backed human checks for items that cannot be safely automated.
- `workflow/compliance_review.json`: official URLs, retrieval date, reviewer, and mandatory next review.

## 5. AI audit mechanism

`scripts/log_ai_usage.py` appends the required fields to `logs/ai_usage.jsonl` and marks core work explicitly. `scripts/check_ai_review.py` blocks any core record left at `pending`; `scripts/generate_ai_disclosure.py` generates `support_materials/AI工具使用详情.md` from the log without inventing interactions. The final gate also requires the human-checked PDF and paper statement.

Infrastructure creation is not logged as contest modeling. During the contest, every AI-assisted model, formula, algorithm, data conclusion, numerical result, or statistical conclusion must be logged and human-reviewed.

## 6. CUMCM 2026 compliance mechanism

The local cache was checked against official pages on 2026-08-09:

- [2026 participation rules](https://www.mcm.edu.cn/html_cn/node/9d8e511fe7a1447b35f53a82c908e2e0.html)
- [2026 paper-format specification](https://www.mcm.edu.cn/html_cn/node/4cd596519c9eb9fbd866398f6df0caa3.html)
- [Official AI-tool rule currently referenced by the 2026 rules](https://www.mcm.edu.cn/html_cn/node/eebcfb6dc37fd2de9603dc16026fdf01.html)

The gate checks official-review freshness, audit severity, source/result provenance, input hashes, reproducibility, reference verification, claim review, figure sources, AI pending status, required support files, document signature/size, and signed human attestations for anonymity, abstract/body number consistency, citation correspondence, support completeness, and current formatting. Later official notices always override the cache.

## 7. Tests actually run

- Five `quick_validate.py` Skill validations.
- Python compile check for `scripts/` and `tests/`.
- Ten `unittest` cases: valid minimal project; simple prediction; multi-objective/Pareto; changed/missing data; deliberate unit error/P0 route; paper/result mismatch; pending AI core work; missing reference; blocking key P1; source-hashing competition start.
- `hash_inputs.py` on a real fixture.
- `run_experiment.py` executing a real Python child process with fixed seed and logged output in the isolated test workspace.
- `check_reproducibility.py` on the isolated experiment log.
- `smoke_test.py` structural/schema/safe-block check.
- Main-workspace reproducibility and FINAL gate runs, both expected to fail in bootstrap state.

## 8. Test results

- Skill validation: **5/5 PASS**.
- Compilation: **PASS**.
- Fault-injection/unit tests: **10/10 PASS**.
- Isolated experiment execution: **PASS**.
- Isolated reproducibility check: **PASS**.
- Structure smoke test: **PASS**.
- Bootstrap reproducibility: **EXPECTED FAIL** (`no successful experiment is recorded`).
- Bootstrap FINAL gate: **EXPECTED FAIL** with explicit missing evidence/signoffs in `audit/final_gate_report.md` and `.json`.

Execution notes: the first Skill-validator attempt used Windows' GBK default and stopped on a UTF-8 arrow; rerunning with `PYTHONUTF8=1` passed all Skills. The first temporary-test layout hit a Windows sandbox ACL restriction; tests were moved to a pre-created isolated workspace and then passed. Generated test files and bytecode caches were removed; only sentinels remain.

## 9. Dependencies not installed

No third-party runtime dependency is required by the infrastructure scripts; they use the Python standard library and were tested with Python 3.13. `environment.yml` allows Python 3.11–3.13. Conda is optional and was not invoked.

No Markdown-to-PDF converter is bundled. `AI工具使用详情.pdf` must be generated and visually checked using the team's approved document tool before final submission. Problem-specific modeling libraries must be added with pinned versions only when selected and then captured in the experiment environment.

## 10. Human work still required

1. Make the initial Git commit so experiment logs can record a real commit hash instead of `UNAVAILABLE`.
2. Immediately before the contest and after problem release, re-check official national and local-area rules and update `workflow/compliance_review.json`.
3. Put the official problem and attachments under `data/raw/` without modifying them.
4. Perform the actual framing, modeling, implementation, experiments, evidence construction, writing, and independent audit.
5. Log and review every core AI-assisted operation; create the current paper AI statement and `AI工具使用详情.pdf`.
6. Verify all references against authoritative sources and register citation locations.
7. Fill and sign `workflow/final_attestations.json` only after inspecting its cited evidence.
8. Configure the real final PDF/Word path in `workflow/final_gate_config.json`, check anonymity/format/size, package supporting materials, and run the final gate.

## 11. Formal contest startup command

First copy the official statement/attachments into `data/raw/`, then run PowerShell from the repository root (repeat `--problem-file` for every official attachment):

```powershell
$env:PYTHONUTF8 = '1'
python scripts/smoke_test.py
python scripts/start_competition.py --problem-id 2026-A --problem-file data/raw/problem.pdf --problem-file data/raw/attachment.xlsx --actor "team-member-name"
```

This hashes and registers the official sources but intentionally leaves the state at `INIT`. Next, invoke `$cumcm-problem-framing` in Codex and prohibit algorithm selection until its gate is complete. Advance auditable states with `scripts/update_state.py`; run experiments through `scripts/run_experiment.py`; and attempt final promotion only with:

```powershell
python scripts/final_gate.py --promote
```

Never interpret a bootstrap `FINAL_GATE = FAIL` as an infrastructure failure; it is the required safe default until real submission evidence exists.

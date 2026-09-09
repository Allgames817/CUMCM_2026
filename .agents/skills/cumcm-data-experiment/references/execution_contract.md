# Execution contract

Use [experiment schema](../../../../schemas/experiment.schema.json) and
[data contract](../../../../schemas/data_contract.schema.json).

Inspection: field definitions/units, missing sentinels, duplicates, outliers,
sample counts, time/entity boundaries and source legitimacy. Preserve raw data;
document transformations and reasons in processed-data metadata. Inspect EDA
plots but never infer causality from visual association alone.

Predeclare training/validation/test separation, grouping/time restrictions and
leakage checks when applicable. Fit preprocessing only on training data. Record
the case where prediction splits are not applicable and why.

Run baseline/main/backup comparisons under comparable inputs/budgets. Plan
parameter scans, sensitivity, robustness, ablation and error analysis according
to the mechanism; mark inapplicable analyses with reasons. For optimization,
check feasibility, constraint residuals, convergence/stopping and optimality gap
before claiming an optimum. For numerical dynamics check step/grid stability.

`run_experiment.py` writes `experiments/registry.json` and retains the old
`logs/experiment_log.csv`. Supply --question-id, --hypothesis, --role,
--decision-id, --code and --output. New outputs must not exist before the run:
choose a fresh per-run directory. Failure produces empty metrics and no usable
result files, while retaining notes/return code and actual partial files.
Interrupted runs remain running and cannot support claims. Failed runs are never
deleted to improve the apparent success rate.

Register outputs as result nodes in `paper/artifact_registry.json`, dependent on
the experiment node and hashed source model/code. Record validation decisions
in `logs/decisions.json`, with the narrative in `logs/decision_log.md`.
Seeded reruns use fresh paths and compare numeric tolerances declared in advance;
byte hashes detect drift but are not a substitute for rerunning the model.

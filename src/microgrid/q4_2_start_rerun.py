"""Q4.2 production entry: latest Q2 core + causal S4 planning prices.

Physical forecast, 48-hour risk LP, target-SOC execution and planning-row
clock are the current Q2 implementations. This module only swaps the planning
tariff for a causal Attachment-4 estimator and settles with actual S4 prices.
"""
from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import platform
import random
import sys
import time
from pathlib import Path

import numpy as np

from src.microgrid.data import dump, sha256
from src.microgrid.main_run import (
    _daily_rows,
    export_tables,
    peak_memory,
    replay,
    summarize_core,
)
from src.microgrid.physics import FEEDBACK_CPLUS, FEEDBACK_TARGET_INVENTORY
from src.microgrid.q2_forecast import FORECAST_POLICIES, V2_WEEKDAY4W_LOAD_PV7D
from src.microgrid.q2_start_rerun import build_planning_row_source
from src.microgrid.q4_price import CAUSAL_S4_MEAN7, PRICE_MODES
from src.microgrid.run import csv_write, error_metrics
from src.microgrid.time_axis import E0_KWH, TIME_AXIS_ID, canonical_bootstrap_record


Q42_DEFAULT_FORECAST_POLICY = V2_WEEKDAY4W_LOAD_PV7D
Q42_DEFAULT_CANDIDATE = "risk"
Q42_DEFAULT_ALPHA = 0.8


def run(args: argparse.Namespace) -> None:
    started, cpu_started = time.perf_counter(), time.process_time()
    seed = int(os.environ["CUMCM_RANDOM_SEED"])
    random.seed(seed)
    np.random.seed(seed)
    np.random.default_rng(seed)
    if not hasattr(args, "feedback_rule"):
        args.feedback_rule = FEEDBACK_TARGET_INVENTORY
    destination = args.output_dir
    destination.mkdir(parents=True, exist_ok=False)
    with np.load(args.inputs, allow_pickle=False) as raw:
        if len(raw["dates"]) != 365 or str(raw["dates"][0]) != "2025-01-01":
            raise ValueError("Expected the complete source-labelled 2025 input")
        source, boundary = build_planning_row_source(raw)
        bootstrap = canonical_bootstrap_record()
        arrays, versions, diagnostics = replay(
            source, "Q4.2", args.candidate, seed, allowed_updates=(),
            initial_energy=E0_KWH, alpha=args.alpha,
            forecast_policy=args.forecast_policy,
            time_axis=TIME_AXIS_ID,
            price_mode=args.price_mode,
            feedback_rule=args.feedback_rule,
            end_day=None if args.days == 365 else args.days,
        )

    if args.days == 365:
        start = int(np.flatnonzero(arrays["dates"] == "2025-02-01")[0])
        if start != 31 or len(arrays["dates"]) != 365:
            raise AssertionError("Unexpected planning-row/evaluation boundaries")
    else:
        if args.days != 31:
            raise ValueError("Q4.2 diagnostic day slice must be 31 or 365")
        if len(arrays["dates"]) != 31 or str(arrays["dates"][-1]) != "2025-01-31":
            raise AssertionError("January-only Q4.2 run did not stop at 2025-01-31")
        start = 31
    soc_gap = float(np.max(np.abs(arrays["energy"][1:, 0] - arrays["energy"][:-1, -1])))
    if soc_gap > 1e-5:
        raise AssertionError("SOC is not continuous across planning rows")
    if abs(float(arrays["energy"][0, 0]) - E0_KWH) > 1e-5:
        raise AssertionError("First planning epoch did not start from bootstrap E=6000")
    np.savez_compressed(destination / "arrays.npz", **arrays)
    with (destination / "versions.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
        for item in versions:
            handle.write(json.dumps(item, ensure_ascii=False, allow_nan=False) + "\n")
    with (destination / "planner_diagnostics.jsonl").open(
        "w", encoding="utf-8", newline="\n"
    ) as handle:
        for item in diagnostics:
            handle.write(json.dumps(item, ensure_ascii=False, allow_nan=False) + "\n")
    daily = _daily_rows(arrays, diagnostics, "Q4.2")
    csv_write(destination / "daily.csv", daily)
    all_days = summarize_core(arrays)
    if args.days == 365:
        export_tables(destination, arrays, start, "Q4.2", time_axis=TIME_AXIS_ID)
        measured = summarize_core(arrays, start)
    else:
        measured = dict(all_days)
    if args.feedback_rule == FEEDBACK_CPLUS:
        tag = "Q42-CPLUS"
        inherited = "Q2-CPLUS"
    else:
        tag = {
            "baseline": "Q42-B",
            "main": "Q42-M",
            "risk": "Q42-R",
        }[args.candidate]
        inherited = "Q2-" + {"baseline": "B", "main": "M", "risk": "R"}[args.candidate]
    measured.update(
        scenario="Q4.2",
        model=tag,
        inherited_q2_core=inherited,
        role="main" if args.candidate == "risk" else args.candidate,
        candidate=args.candidate,
        feedback_rule=args.feedback_rule,
        forecast_policy=args.forecast_policy,
        alpha=float(args.alpha) if args.candidate == "risk" else None,
        alpha_definition="empirical_residual_quantile_level",
        alpha_retuned=False,
        price_mode=args.price_mode,
        price_mode_implementable=args.price_mode != "oracle_s4",
        random_seed=seed,
        a001_version="v3-start-label",
        time_axis=TIME_AXIS_ID,
        decision_epoch="d 00:00",
        planning_epoch="d 00:10",
        evaluation_start=None if args.days != 365 else "2025-02-01",
        evaluation_end=None if args.days != 365 else "2025-12-31",
        evaluation_days=0 if args.days != 365 else 334,
        warmup_planning_rows=min(31, len(arrays["dates"])),
        warmup_known_cost_yuan=float(arrays["total_cost"][:min(start, len(arrays["dates"]))].sum()),
        january_only=args.days != 365,
        jan1_bootstrap={
            "interval": "2025-01-01T00:00:00/00:10:00",
            "energy_start_kwh": float(bootstrap.energy_before_kwh),
            "energy_end_kwh": float(bootstrap.energy_after_kwh),
            "uses_observation_at_0010": bootstrap.uses_observation_at_0010,
        },
        all_complete_days_physical_pass=all_days["physical_pass"],
        all_complete_days_ledger_pass=all_days["ledger_pass"],
        degraded_days=sum(row["degraded"] for row in daily),
        implementation_seconds=time.perf_counter() - started,
        cpu_seconds=time.process_time() - cpu_started,
        human_review_status="pending",
        headline_status=(
            "COMPUTED_EXPERIMENT_CANDIDATE_PENDING_HEADLINE_REVIEW"
            if args.feedback_rule == FEEDBACK_CPLUS
            else "COMPUTED_FROZEN_ALPHA_BASELINE_PENDING_HEADLINE_REVIEW"
        ),
        **peak_memory(),
    )
    if args.days == 365:
        measured["forecast_errors"] = {
            key: {
                "unit": unit,
                "published_unbuffered_planning_epoch": error_metrics(
                    arrays[key][start:], arrays[hat][start:]
                ),
            }
            for key, hat, unit in (
                ("load", "load_hat_initial", "kWh"),
                ("pv", "pv_hat_initial", "kWh"),
                ("price", "price_hat_initial", "yuan/kWh"),
            )
        }
    boundary["jan1_bootstrap"] = measured["jan1_bootstrap"]
    dump(destination / "boundary.json", boundary)
    dump(
        destination / "environment.json",
        {
            "python": sys.version,
            "executable": sys.executable,
            "platform": platform.platform(),
            "packages": {
                package: importlib.metadata.version(package)
                for package in ("numpy", "scipy", "openpyxl")
            },
            "random_seed": seed,
            "input_sha256": sha256(args.inputs),
            "run_id": args.run_id,
            "model": measured["model"],
            "forecast_policy": args.forecast_policy,
            "price_mode": args.price_mode,
            "feedback_rule": args.feedback_rule,
            "alpha": float(args.alpha) if args.candidate == "risk" else None,
            "days": int(args.days),
            "time_axis": TIME_AXIS_ID,
            **peak_memory(),
        },
    )
    dump(destination / "all_days_checks.json", all_days)
    if not (
        measured["physical_pass"]
        and measured["ledger_pass"]
        and all_days["physical_pass"]
        and all_days["ledger_pass"]
        and soc_gap <= 1e-5
    ):
        raise RuntimeError("Planning-row Q4.2 physical/accounting checks failed")
    dump(destination / "metrics.json", measured)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", choices=("baseline", "main", "risk"),
                        default=Q42_DEFAULT_CANDIDATE)
    parser.add_argument("--alpha", type=float, default=Q42_DEFAULT_ALPHA)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--forecast-policy", choices=FORECAST_POLICIES,
        default=Q42_DEFAULT_FORECAST_POLICY,
    )
    parser.add_argument("--price-mode", choices=PRICE_MODES, default=CAUSAL_S4_MEAN7)
    parser.add_argument(
        "--feedback-rule",
        choices=(FEEDBACK_TARGET_INVENTORY, FEEDBACK_CPLUS),
        default=FEEDBACK_TARGET_INVENTORY,
        help="Q4.2 executor. Default keeps the frozen target-inventory path.",
    )
    parser.add_argument("--days", type=int, default=365)
    parsed = parser.parse_args()
    if not 0 < parsed.alpha <= 1:
        parser.error("--alpha must lie in (0, 1]")
    if parsed.candidate != "risk" and parsed.alpha != Q42_DEFAULT_ALPHA:
        parser.error("--alpha is only configurable for the risk candidate")
    if parsed.feedback_rule == FEEDBACK_CPLUS and parsed.candidate != "risk":
        parser.error("--feedback-rule cplus is only valid with --candidate risk")
    if parsed.days not in (31, 365):
        parser.error("--days must be 31 (January calibration) or 365 (annual)")
    run(parsed)

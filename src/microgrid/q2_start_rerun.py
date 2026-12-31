"""Q2 rerun on the approved planning-row time axis [d 00:10, d+1 00:10).

The unique bootstrap interval
[2025-01-01 00:00, 00:10) is idle-held at 6000 kWh. The daily ordinary-purchase
plan is formed at d 00:00 from E(d 00:00). Replay then executes the committed
row starting at 2025-01-01 00:10 using attachment rows in source order.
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
from datetime import date
from pathlib import Path

import numpy as np

from src.microgrid.data import dump, sha256
from src.microgrid.main_run import (
    _daily_rows,
    export_tables,
    model_id,
    peak_memory,
    replay,
    summarize_core,
)
from src.microgrid.run import csv_write, error_metrics
from src.microgrid.q2_forecast import (
    FORECAST_POLICIES,
    V1_7D_SAME_SLOT,
    V2_WEEKDAY4W_LOAD_PV7D,
)
from src.microgrid.start_time import calendar_rows
from src.microgrid.physics import FEEDBACK_CPLUS, FEEDBACK_TARGET_INVENTORY
from src.microgrid.time_axis import (
    E0_KWH,
    TIME_AXIS_ID,
    canonical_bootstrap_record,
)


Q2_DEFAULT_FORECAST_POLICY = V2_WEEKDAY4W_LOAD_PV7D


def build_calendar_source(raw: np.lib.npyio.NpzFile) -> tuple[dict[str, np.ndarray], dict]:
    """Legacy civil-midnight packaging retained for frozen-path tooling."""
    load, load_spill = calendar_rows(raw["load"])
    pv, pv_spill = calendar_rows(raw["pv"])
    pv_kw, pv_kw_spill = calendar_rows(raw["pv_kw"])
    prices, price_spill = calendar_rows(raw["prices"])
    fixed_prices = np.r_[raw["fixed_prices"][-1], raw["fixed_prices"][:-1]]
    if not all(np.isnan(values[0, 0]) for values in (load, pv, pv_kw, prices)):
        raise AssertionError("Expected the sole unknown annual boundary at Jan 1 midnight")
    for values in (load, pv, pv_kw, prices):
        if not np.isfinite(values[1:]).all():
            raise ValueError("Unexpected missing value after the first annual boundary")
    source = {
        "dates": np.asarray(raw["dates"])[1:].copy(),
        "load": load[1:].copy(),
        "pv": pv[1:].copy(),
        "pv_kw": pv_kw[1:].copy(),
        "prices": prices[1:].copy(),
        "fixed_prices": fixed_prices.copy(),
    }
    boundary = {
        "interpretation": "LEGACY civil-midnight packaging; superseded by planning_row_0010",
        "unknown_interval": "2025-01-01T00:00:00/00:10:00",
        "unknown_values_imputed": False,
        "deprecated": True,
        "last_source_spill": {
            "interval": "2026-01-01T00:00:00/00:10:00",
            "load_kwh": float(load_spill),
            "pv_kwh": float(pv_spill),
            "pv_kw": float(pv_kw_spill),
            "price_yuan_per_kwh": float(price_spill),
            "used_in_2025_evaluation": False,
        },
    }
    return source, boundary


def january_first_known_ledger(raw: np.lib.npyio.NpzFile, fixed_prices: np.ndarray) -> dict:
    """Legacy Jan-1 civil ledger retained for frozen-path tooling."""
    load = np.asarray(raw["load"][0, :-1], dtype=float)
    pv = np.asarray(raw["pv"][0, :-1], dtype=float)
    price = np.asarray(fixed_prices[1:], dtype=float)
    emergency = np.maximum(load - pv, 0.0)
    surplus = np.maximum(pv - load, 0.0)
    return {
        "date": "2025-01-01",
        "known_slots": 143,
        "excluded_unknown_slots": 1,
        "ordinary_kwh": 0.0,
        "emergency_kwh": float(emergency.sum()),
        "surplus_kwh": float(surplus.sum()),
        "known_emergency_cost_yuan": float(5.0 * np.dot(price, emergency)),
        "energy_start_kwh": 6000.0,
        "energy_end_kwh": 6000.0,
        "known_slots_physical_pass": True,
        "complete_day_training_eligible": False,
        "deprecated": True,
    }


def build_planning_row_source(raw: np.lib.npyio.NpzFile) -> tuple[dict[str, np.ndarray], dict]:
    """Keep attachment rows: each date d is [d 00:10, d+1 00:10)."""
    load = np.asarray(raw["load"], dtype=float)
    pv = np.asarray(raw["pv"], dtype=float)
    pv_kw = np.asarray(raw["pv_kw"], dtype=float)
    prices = np.asarray(raw["prices"], dtype=float)
    fixed = np.asarray(raw["fixed_prices"], dtype=float)
    dates = np.asarray(raw["dates"])
    if load.shape != (365, 144) or str(dates[0]) != "2025-01-01":
        raise ValueError("Expected 365 source-labelled 2025 rows")
    if not all(np.isfinite(arr).all() for arr in (load, pv, pv_kw, prices, fixed)):
        raise ValueError("Source planning-row values must be finite")
    source = {
        "dates": dates.copy(),
        "load": load.copy(),
        "pv": pv.copy(),
        "pv_kw": pv_kw.copy(),
        "prices": prices.copy(),
        "fixed_prices": fixed.copy(),
    }
    bootstrap = canonical_bootstrap_record()
    boundary = {
        "interpretation": "Approved Q2 time semantics: planning row = [d 00:10, d+1 00:10)",
        "time_axis": TIME_AXIS_ID,
        "planning_epoch": "d 00:10",
        "decision_epoch": "d 00:00",
        "committed_window": "[d 00:10, d+1 00:10)",
        "bootstrap_interval": "2025-01-01T00:00:00/00:10:00",
        "bootstrap_decision_rule_id": bootstrap.decision_rule_id,
        "bootstrap_settlement_rule_id": bootstrap.settlement_rule_id,
        "unknown_values_imputed": False,
        "energy_2025_01_01_00_kwh": float(bootstrap.energy_before_kwh),
        "energy_2025_01_01_00_10_kwh": float(bootstrap.energy_after_kwh),
        "information_available_at_epoch": (
            "observations with timestamp <= d 00:00; P(d 00:10) is execution feedback only"
        ),
        "forecast_history_policy": "complete previous planning rows only",
        "first_planning_row": "2025-01-01",
        "evaluation_rows": "2025-02-01..2025-12-31",
        "february_soc_reset": False,
    }
    return source, boundary


def run(args: argparse.Namespace) -> None:
    started, cpu_started = time.perf_counter(), time.process_time()
    seed = int(os.environ["CUMCM_RANDOM_SEED"])
    random.seed(seed)
    np.random.seed(seed)
    np.random.default_rng(seed)
    destination = args.output_dir
    destination.mkdir(parents=True, exist_ok=False)
    with np.load(args.inputs, allow_pickle=False) as raw:
        if len(raw["dates"]) != 365 or str(raw["dates"][0]) != "2025-01-01":
            raise ValueError("Expected the complete source-labelled 2025 input")
        source, boundary = build_planning_row_source(raw)
        bootstrap = canonical_bootstrap_record()
        arrays, versions, diagnostics = replay(
            source, "Q2", args.candidate, seed, allowed_updates=(),
            initial_energy=E0_KWH, alpha=args.alpha,
            forecast_policy=args.forecast_policy,
            time_axis=TIME_AXIS_ID,
            feedback_rule=args.feedback_rule,
        )

    start = int(np.flatnonzero(arrays["dates"] == "2025-02-01")[0])
    if start != 31 or len(arrays["dates"]) != 365:
        raise AssertionError("Unexpected planning-row/evaluation boundaries")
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
    daily = _daily_rows(arrays, diagnostics, "Q2")
    csv_write(destination / "daily.csv", daily)
    export_tables(destination, arrays, start, "Q2", time_axis=TIME_AXIS_ID)
    measured = summarize_core(arrays, start)
    all_days = summarize_core(arrays)
    model_base = (
        "Q2-CPLUS" if args.feedback_rule == FEEDBACK_CPLUS
        else model_id("Q2", args.candidate)
    )
    measured.update(
        scenario="Q2",
        model=model_base + "-DCLK0000"
              + ("-FPV2" if args.forecast_policy != V1_7D_SAME_SLOT else ""),
        role="main" if args.candidate == "risk" else args.candidate,
        candidate=args.candidate,
        feedback_rule=args.feedback_rule,
        q2_final_variant=(
            "cplus" if args.feedback_rule == FEEDBACK_CPLUS
            else "legacy_r48" if args.candidate == "risk"
            else args.candidate
        ),
        forecast_policy=args.forecast_policy,
        alpha=float(args.alpha) if args.candidate == "risk" else None,
        random_seed=seed,
        a001_version="v3-start-label",
        time_axis=TIME_AXIS_ID,
        decision_epoch="d 00:00",
        planning_epoch="d 00:10",
        source_rows_mapped_across_adjacent_dates=False,
        template_row_identity_export=True,
        evaluation_start="2025-02-01",
        evaluation_end="2025-12-31",
        evaluation_days=334,
        warmup_planning_rows=31,
        warmup_known_cost_yuan=float(arrays["total_cost"][:start].sum()),
        jan1_bootstrap={
            "interval": "2025-01-01T00:00:00/00:10:00",
            "energy_start_kwh": float(bootstrap.energy_before_kwh),
            "energy_end_kwh": float(bootstrap.energy_after_kwh),
            "decision_rule_id": bootstrap.decision_rule_id,
            "settlement_rule_id": bootstrap.settlement_rule_id,
            "uses_observation_at_0010": bootstrap.uses_observation_at_0010,
        },
        all_complete_days_physical_pass=all_days["physical_pass"],
        all_complete_days_ledger_pass=all_days["ledger_pass"],
        all_days_physical_pass=all_days["physical_pass"],
        degraded_days=sum(row["degraded"] for row in daily),
        degraded_plans=sum(item.get("degraded", False) for item in diagnostics),
        intraday_revisions=0,
        planning_events=len(versions),
        allowed_updates=[],
        solve_days=sum(
            any(item.get("primary") for item in diagnostics if item["date"] == row["date"])
            for row in daily
        ),
        primary_unproven_plans=sum(
            item.get("primary") is not None
            and not item["primary"].get("certificate", {}).get("passed", False)
            for item in diagnostics
        ),
        secondary_unproven_plans=sum(
            item.get("policy_status") == "SECONDARY_OPTIMUM_NOT_PROVEN"
            for item in diagnostics
        ),
        implementation_seconds=time.perf_counter() - started,
        cpu_seconds=time.process_time() - cpu_started,
        human_review_status="pending",
        scientific_scope=(
            "Approved planning-row time semantics replay; technical checks do not "
            "constitute human approval of headline results."
        ),
        **peak_memory(),
    )
    measured["emergency_purchase_slot_ratio"] = (
        measured["emergency_positive_slot_count"] / measured["slots"]
    )
    measured["solver_failure_fallback_count"] = measured["degraded_plans"]
    measured["physical_constraint_violation_count"] = (
        0 if measured["physical_pass"] and measured["all_complete_days_physical_pass"] else 1
    )
    if args.candidate == "risk":
        evaluation_dates = set(map(str, arrays["dates"][start:]))
        risk_diagnostics = [
            item for item in diagnostics
            if item["date"] in evaluation_dates and item.get("lookahead_available", False)
        ]
        measured["rolling_horizon"] = {
            "horizon_slots": 288,
            "committed_slots": 144,
            "horizon_window": "[d 00:10, d+2 00:10)",
            "committed_window": "[d 00:10, d+1 00:10)",
            "decision_epoch": "d 00:00",
            "tariff_construction": "repeat_known_fixed_144_slot_tariff_twice_timestamp_aligned",
            "solved_evaluation_days": len(risk_diagnostics),
            "planned_first_day_end_energy_kwh": [
                item["planned_first_day_end_energy_kwh"] for item in risk_diagnostics
            ],
            "planned_horizon_end_energy_kwh": [
                item["planned_horizon_end_energy_kwh"] for item in risk_diagnostics
            ],
            "actual_daily_end_energy_kwh": arrays["energy"][start:, -1].tolist(),
            "actual_daily_end_energy_summary": {
                "minimum": float(arrays["energy"][start:, -1].min()),
                "q25": float(np.quantile(arrays["energy"][start:, -1], 0.25)),
                "median": float(np.quantile(arrays["energy"][start:, -1], 0.5)),
                "q75": float(np.quantile(arrays["energy"][start:, -1], 0.75)),
                "maximum": float(arrays["energy"][start:, -1].max()),
            },
        }
    measured["forecast_errors"] = {
        key: {
            "unit": unit,
            "published_unbuffered_planning_epoch": error_metrics(
                arrays[key][start:], arrays[hat][start:]
            ),
            "yesterday_reference": error_metrics(
                arrays[key][start:], arrays[key][start - 1 : -1]
            ),
        }
        for key, hat, unit in (
            ("load", "load_hat_initial", "kWh"),
            ("pv", "pv_hat_initial", "kWh"),
            ("price", "price_hat_initial", "yuan/kWh"),
        )
    }
    actual_net = arrays["load"][start:] - arrays["pv"][start:]
    forecast_net = arrays["load_hat_initial"][start:] - arrays["pv_hat_initial"][start:]
    measured["forecast_errors"]["net_load"] = {
        "unit": "kWh",
        "published_unbuffered_planning_epoch": error_metrics(actual_net, forecast_net),
    }
    weekdays = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    measured["weekday_load_forecast_errors"] = {
        weekday: error_metrics(
            arrays["load"][start:][mask],
            arrays["load_hat_initial"][start:][mask],
        )
        for weekday_index, weekday in enumerate(weekdays)
        for mask in [[
            date.fromisoformat(str(value)).weekday() == weekday_index
            for value in arrays["dates"][start:]
        ]]
    }
    measured["monthly"] = {
        f"2025-{month:02}": {
            key: sum(
                row[key]
                for row in daily
                if row["date"].startswith(f"2025-{month:02}")
            )
            for key in (
                "total_cost_yuan",
                "ordinary_cost_yuan",
                "base_cost_yuan",
                "adjustment_cost_yuan",
                "emergency_cost_yuan",
                "emergency_kwh",
            )
        }
        for month in range(2, 13)
    }
    boundary["jan1_bootstrap"] = measured["jan1_bootstrap"]
    boundary["first_replay_energy_kwh"] = float(arrays["energy"][0, 0])
    boundary["soc_row_continuity_max_abs"] = soc_gap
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
            "random_draws": 0,
            "input_sha256": sha256(args.inputs),
            "run_id": args.run_id,
            "model": measured["model"],
            "forecast_policy": args.forecast_policy,
            "feedback_rule": args.feedback_rule,
            "a001_version": measured["a001_version"],
            "time_axis": measured["time_axis"],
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
        raise RuntimeError("Planning-row Q2 physical/accounting checks failed")
    dump(destination / "metrics.json", measured)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", choices=("baseline", "main", "risk"), required=True)
    parser.add_argument("--alpha", type=float, default=0.8)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--forecast-policy", choices=FORECAST_POLICIES,
        default=Q2_DEFAULT_FORECAST_POLICY,
    )
    parser.add_argument(
        "--feedback-rule",
        choices=(FEEDBACK_TARGET_INVENTORY, FEEDBACK_CPLUS),
        default=FEEDBACK_TARGET_INVENTORY,
        help="Q2-only executor. Default keeps the legacy target-inventory path.",
    )
    parsed = parser.parse_args()
    if not 0 < parsed.alpha <= 1:
        parser.error("--alpha must lie in (0, 1]")
    if parsed.candidate != "risk" and parsed.alpha != 0.8:
        parser.error("--alpha is only configurable for the risk candidate")
    if parsed.feedback_rule == FEEDBACK_CPLUS and parsed.candidate != "risk":
        parser.error("--feedback-rule cplus is only valid with --candidate risk")
    run(parsed)

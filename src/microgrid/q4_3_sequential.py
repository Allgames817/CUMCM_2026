"""Q4.3 production entry: latest Q3-BSEQ / Q3-M6H + causal S4 prices.

Load/PV/risk, remaining-contract or six-hour revision, predicted emergency,
execution and version ledger are the current Q3 sequential implementations.
This module freezes a 00:00 causal price forecast and settles every financial
term with the actual Attachment-4 delivery price.
"""
from __future__ import annotations

import argparse
import os
import platform
import random
import sys
from pathlib import Path

import numpy as np

from src.microgrid.data import dump, sha256
from src.microgrid.q3_sequential import POLICIES, policy_name, run_policy
from src.microgrid.q4_entry import Q43_RESELECT_WARNING
from src.microgrid.q4_price import CAUSAL_S4_MEAN7, ORACLE_S4, Q3_PRICE_MODES, S1_FIXED


def parse_hours(value):
    if value is None or str(value).strip().lower() in {"", "none"}:
        return ()
    hours = tuple(int(part.strip()) for part in str(value).split(",") if part.strip())
    if any(hour not in (6, 12, 18) for hour in hours) or len(set(hours)) != len(hours):
        raise ValueError("hours must be a unique subset of 6,12,18")
    return tuple(sorted(hours))


def load_source(path: Path) -> dict:
    with np.load(path, allow_pickle=False) as raw:
        source = {
            key: raw[key].copy()
            for key in ("load", "pv", "dates", "fixed_prices", "forecast_hourly_kw", "prices")
        }
    if source["load"].shape != (365, 144):
        raise ValueError("Expected 365 planning-row Attachment-2 days")
    return source


def evening_flags(args):
    """Read L18/RCAL switches; missing attributes stay off so old callers are unchanged."""
    return (
        bool(getattr(args, "evening_load_correct", False)),
        bool(getattr(args, "evening_residual_recalibrate", False)),
    )


def resolve_model_id(mode, evening_load_correct, evening_residual_recalibrate):
    if mode != "main":
        return "Q43-BSEQ"
    if evening_residual_recalibrate:
        return "Q43-M6H-L18-RCAL"
    if evening_load_correct:
        return "Q43-M6H-L18"
    return "Q43-M6H"


def resolve_inherited(mode, evening_load_correct, evening_residual_recalibrate):
    if mode != "main":
        return "Q3-BSEQ"
    if evening_residual_recalibrate:
        return "Q3-M6H-L18-RCAL"
    if evening_load_correct:
        return "Q3-M6H-L18"
    return "Q3-M6H"


def write_environment(args, seed, model_id):
    import scipy
    load_correct, rcal = evening_flags(args)
    dump(args.output_dir / "environment.json", {
        "python": sys.version, "platform": platform.platform(),
        "numpy": np.__version__, "scipy": scipy.__version__, "seed": seed,
        "input_sha256": sha256(args.inputs), "command": sys.argv,
        "model_id": model_id, "price_mode": args.price_mode,
        "alpha": float(args.alpha),
        "evening_load_correct": load_correct,
        "evening_residual_recalibrate": rcal,
        "code_sha256": {
            str(path): sha256(path) for path in (
                Path(__file__),
                Path("src/microgrid/q3_sequential.py"),
                Path("src/microgrid/planner.py"),
                Path("src/microgrid/q3_ledger.py"),
                Path("src/microgrid/q4_price.py"),
            )
        },
    })


def summary_record(args, revision, model_id, inherited, hours, metrics, *,
                   policies=None, freeze=None, results=None):
    selected_hours = list(hours)
    return {
        "mode": args.mode,
        "revision": revision,
        "model_id": model_id,
        "inherited_q3_core": inherited,
        "price_mode": args.price_mode,
        "price_forecast_frozen_at": None if args.price_mode == ORACLE_S4 else "d 00:00",
        "price_mode_implementable": args.price_mode != ORACLE_S4,
        "alpha": float(args.alpha),
        "alpha_definition": "nonnegative_empirical_net_load_quantile_by_release_and_lead",
        "alpha_retuned": False,
        "evening_load_correct": bool(getattr(args, "evening_load_correct", False)),
        "evening_residual_recalibrate": bool(getattr(args, "evening_residual_recalibrate", False)),
        "hours": selected_hours,
        "days": args.days,
        "selected": metrics,
        "policies": policies,
        "frozen_selection": freeze,
        "ex_post_full_year_best": (
            min(results, key=lambda row: row["full_year"]["total_cost_yuan"])["hours"]
            if results else None
        ),
        "ex_post_evaluation_best": (
            min(results, key=lambda row: row["evaluation"].get("total_cost_yuan", 0))["hours"]
            if results else None
        ),
        "headline_status": "COMPUTED_FROZEN_ALPHA_BASELINE_PENDING_HEADLINE_REVIEW",
        "human_review_status": "pending",
        "u_selection": (
            "january_15_31_minimum_total_cost; Q3 selected hours not reused"
            if freeze else "single_policy_no_january_selection"
        ),
        "status": "COMPUTED_PENDING_INDEPENDENT_VERIFICATION",
    }


def run_selected_hours(args, source, seed, revision, hours):
    load_correct, rcal = evening_flags(args)
    return run_policy(
        source, hours, seed, args.output_dir / policy_name(hours),
        revision=revision, days=args.days, price_mode=args.price_mode,
        alpha=args.alpha,
        evening_load_correct=load_correct,
        evening_residual_recalibrate=rcal,
    )


def run_january_selection(args, source, seed, revision):
    validations = []
    for hours in POLICIES:
        validations.append(run_policy(
            source, hours, seed,
            args.output_dir / ("validation_" + policy_name(hours)),
            revision=revision, days=31, price_mode=args.price_mode,
            alpha=args.alpha,
        ))
    winner = min(validations, key=lambda row: row["january_validation"]["total_cost_yuan"])
    freeze = {
        "hours": list(winner["hours"]),
        "selection_period": "2025-01-15/2025-01-31",
        "criterion": "minimum validation total cost; predefined policy order breaks exact ties",
        "test_used_for_selection": False,
        "mode": args.mode,
        "revision": revision,
        "price_mode": args.price_mode,
        "alpha": float(args.alpha),
        "alpha_retuned": False,
    }
    dump(args.output_dir / "selected_policy.json", freeze)
    results = []
    for hours in POLICIES:
        results.append(run_policy(
            source, hours, seed, args.output_dir / policy_name(hours),
            revision=revision, days=args.days, price_mode=args.price_mode,
            alpha=args.alpha,
        ))
    for validation, full in zip(validations, results):
        if validation["january_validation"] != full["january_validation"]:
            raise RuntimeError("January replay differs from frozen validation")
    chosen = next(row for row in results if row["hours"] == freeze["hours"])
    return chosen, freeze, results


def run(args: argparse.Namespace) -> None:
    seed = int(os.environ["CUMCM_RANDOM_SEED"])
    random.seed(seed)
    np.random.seed(seed)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    load_correct, rcal = evening_flags(args)
    revision = "six_hour" if args.mode == "main" else "remaining"
    model_id = resolve_model_id(args.mode, load_correct, rcal)
    inherited = resolve_inherited(args.mode, load_correct, rcal)
    source = load_source(args.inputs)
    if args.select_on_january:
        metrics, freeze, results = run_january_selection(args, source, seed, revision)
        hours = tuple(metrics["hours"])
        summary = summary_record(
            args, revision, model_id, inherited, hours, metrics,
            policies=results, freeze=freeze, results=results,
        )
    else:
        hours = parse_hours(args.hours)
        metrics = run_selected_hours(args, source, seed, revision, hours)
        summary = summary_record(args, revision, model_id, inherited, hours, metrics)
    dump(args.output_dir / "q4_3_results.json", summary)
    dump(args.output_dir / "metrics.json", metrics)
    write_environment(args, seed, model_id)


def build_parser():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--days", type=int, default=365)
    parser.add_argument("--mode", choices=("baseline", "main"), default="main")
    parser.add_argument("--hours", default=None)
    parser.add_argument("--select-on-january", action="store_true")
    parser.add_argument("--alpha", type=float, default=0.8)
    parser.add_argument(
        "--price-mode",
        choices=tuple(mode for mode in Q3_PRICE_MODES if mode != S1_FIXED),
        default=CAUSAL_S4_MEAN7,
    )
    parser.add_argument(
        "--evening-load-correct", action="store_true",
        help="Q43-M6H-L18: 18:00 uses today's observed afternoon load bias; default off",
    )
    parser.add_argument(
        "--evening-residual-recalibrate", action="store_true",
        help="Q43-M6H-L18-RCAL: recalibrate 18:00 risk from corrected residuals; default off",
    )
    return parser


def parse_args(argv=None):
    parser = build_parser()
    parsed = parser.parse_args(argv)
    if parsed.price_mode == S1_FIXED:
        parser.error("Q4.3 cannot use Q3-only s1_fixed settlement; use s1_proxy")
    if not 0 < parsed.alpha <= 1:
        parser.error("--alpha must lie in (0, 1]")
    if parsed.evening_residual_recalibrate and not parsed.evening_load_correct:
        parser.error("--evening-residual-recalibrate requires --evening-load-correct")
    if parsed.evening_load_correct:
        if parsed.mode != "main":
            parser.error("evening load correction is defined only on Q43-M6H")
        if parsed.select_on_january:
            parser.error("L18/RCAL candidates freeze U={6,12,18} and cannot re-select")
        if parse_hours(parsed.hours) != (6, 12, 18):
            parser.error("Q43-M6H-L18/RCAL freezes hours 6,12,18 and does not re-select U")
    if parsed.select_on_january:
        print("WARNING: " + Q43_RESELECT_WARNING, file=sys.stderr)
        if parsed.days == 365:
            parser.error(
                "Annual Q4.3 replay cannot re-select U. Pass frozen --hours "
                "and omit --select-on-january."
            )
    elif parsed.hours is None:
        parser.error(
            "Pass explicit frozen --hours as in reproduce.py; "
            "do not rely on a silent default and do not re-select U."
        )
    return parsed


if __name__ == "__main__":
    run(parse_args())

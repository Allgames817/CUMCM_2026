"""Recompute Q1 on a complete cyclic representative day.

The source/template order is 00:10,...,23:50,00:00+1.  For the Q1
representative day only, the final source row is the physical 00:00-00:10
slot.  Computation rotates that row to the front, enforces E(00)=E(24)=6000,
and rotates slot results back to the unchanged result1.xlsx row order.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime
import json
import os
from pathlib import Path
import random
import time

import numpy as np
import openpyxl

from src.microgrid.data import attachment_dir
from src.microgrid.q1_start_baseline import dump, endpoint_minutes, sha


RAW = attachment_dir(Path("."))
INITIAL_ENERGY_KWH = 6000.0


def read_source():
    book = openpyxl.load_workbook(RAW / "附件1.xlsx", read_only=True, data_only=True)
    rows = list(book.active.values)[1:]
    book.close()
    values = np.asarray([row[1:4] for row in rows], dtype=float)
    if values.shape != (144, 3) or not np.isfinite(values).all():
        raise ValueError("附件1必须含144行完整的电价、负载和光伏数值")
    endpoints = [endpoint_minutes(row[0]) for row in rows]
    if endpoints != list(range(10, 1441, 10)):
        raise ValueError("附件1时间必须依次为00:10至次日00:00")

    template = openpyxl.load_workbook(RAW / "附件5/result1.xlsx", data_only=False)
    labels = [template["计划购电量"].cell(k + 2, 1).value for k in range(144)]
    template.close()
    for k, label in enumerate(labels):
        left, right = label.split("-")
        if endpoint_minutes(left) != 10 * (k + 1) or endpoint_minutes(right) != 10 * (k + 2):
            raise ValueError(f"result1模板第{k + 2}行时间标签不匹配")
    return values[:, 0], values[:, 1] / 6.0, values[:, 2] / 6.0, labels


def to_physical_day(source_order):
    """Rotate [00:10,...,00:00+1] to [00:00,...,23:50]."""
    values = np.asarray(source_order)
    if values.shape[0] != 144:
        raise ValueError("cyclic Q1 rotation requires exactly 144 slots")
    return np.concatenate((values[-1:], values[:-1]), axis=0)


def to_template_order(physical_order):
    """Inverse rotation: [00:00,...,23:50] to template row order."""
    values = np.asarray(physical_order)
    if values.shape[0] != 144:
        raise ValueError("cyclic Q1 inverse rotation requires exactly 144 slots")
    return np.concatenate((values[1:], values[:1]), axis=0)


def solve_primary_day(load, pv, price, seed):
    """Return the certified first-stage minimum-cost Q1 solution.

    Q1 has no purchase-revision epigraph.  This retains the exact primary
    optimum used for the Q1 headline cost; the ordinary planner's second stage
    is still run independently below as a numerical cross-check.
    """
    from src.microgrid.planner import (
        DECISION_BUDGET_SECONDS,
        ENERGY_TOLERANCE,
        _build_lp,
        _physical,
        _solve,
        recover_storage,
    )

    primary, _, a_eq, b_eq, a_ub, b_ub, lower, upper, *_ = _build_lp(
        load, pv, price, INITIAL_ENERGY_KWH, INITIAL_ENERGY_KWH, None
    )
    started = time.perf_counter()
    result, diagnostics = _solve(
        primary,
        a_eq,
        b_eq,
        a_ub,
        b_ub,
        lower,
        upper,
        seed,
        started + DECISION_BUDGET_SECONDS,
        max(0.01, 1e-6 * float(price @ np.maximum(load - pv, 0.0))),
    )
    certificate = diagnostics.get("certificate", {})
    if result is None or result.status != 0 or not certificate.get("passed", False):
        raise RuntimeError("Q1 primary LP optimum was not numerically certified")
    h = len(load)
    x = np.asarray(result.x, dtype=float)
    g, c, b, w = (x[i * h : (i + 1) * h].copy() for i in range(4))
    energy = np.concatenate(([INITIAL_ENERGY_KWH], x[4 * h : 5 * h]))
    projection = max(float(np.max(-a, initial=0.0)) for a in (g, c, b, w))
    g, c, b, w = (np.maximum(a, 0.0) for a in (g, c, b, w))
    c, b, w = recover_storage(c, b, w)
    physical = _physical(g, c, b, w, energy, load, pv)
    terminal_residual = abs(float(energy[-1]) - INITIAL_ENERGY_KWH)
    if not physical["passed"] or terminal_residual > ENERGY_TOLERANCE or projection > ENERGY_TOLERANCE:
        raise RuntimeError("Q1 primary LP solution failed the independent physical check")
    return {
        "g": g,
        "c": c,
        "b": b,
        "w": w,
        "energy": energy,
        "diagnostics": {
            "solver": diagnostics,
            "primary_optimum_yuan": float(price @ g),
            "physical": physical,
            "terminal_residual_kwh": terminal_residual,
            "nonnegative_projection_max_abs_kwh": projection,
            "elapsed_seconds": time.perf_counter() - started,
        },
    }


def _baseline(load, pv):
    g = np.maximum(load - pv, 0.0)
    w = np.maximum(pv - load, 0.0)
    zero = np.zeros(144)
    return {
        "g": g,
        "c": zero.copy(),
        "b": zero.copy(),
        "w": w,
        "energy": np.full(145, INITIAL_ENERGY_KWH),
    }


def compute(role: str, out: Path):
    from src.microgrid.planner import _physical, plan_day

    seed = int(os.environ["CUMCM_RANDOM_SEED"])
    random.seed(seed)
    np.random.seed(seed)
    np.random.default_rng(seed)
    source_price, source_load, source_pv, labels = read_source()
    price = to_physical_day(source_price)
    load = to_physical_day(source_load)
    pv = to_physical_day(source_pv)
    out.mkdir(parents=True, exist_ok=False)
    raw_hashes = {
        str(path): sha(path)
        for path in (RAW / "附件1.xlsx", RAW / "附件5/result1.xlsx")
    }

    baseline = _baseline(load, pv)
    if role == "baseline":
        plan = baseline
        primary_diagnostics = {
            "policy": "no_storage_purchase_net_load",
            "physical": _physical(
                plan["g"], plan["c"], plan["b"], plan["w"], plan["energy"], load, pv
            ),
        }
        repeat_max = {key: 0.0 for key in ("g", "c", "b", "w", "energy")}
        independent_gap = 0.0
        independent_diagnostics = {"kind": "closed_form_baseline_identity"}
    else:
        plan = solve_primary_day(load, pv, price, seed)
        primary_diagnostics = plan["diagnostics"]
        repeat = solve_primary_day(load, pv, price, seed)
        repeat_max = {
            key: float(np.max(np.abs(plan[key] - repeat[key])))
            for key in ("g", "c", "b", "w", "energy")
        }
        if max(repeat_max.values()) > 1e-9:
            raise RuntimeError("seeded Q1 primary solve was not reproducible")
        independent = plan_day(
            load,
            pv,
            price,
            INITIAL_ENERGY_KWH,
            seed,
            terminal_energy=INITIAL_ENERGY_KWH,
            method="milp",
        )
        independent_diagnostics = independent["diagnostics"]
        if not independent_diagnostics.get("result_usable") or not independent_diagnostics["primary"]["certificate"].get("passed"):
            raise RuntimeError("independent Q1 MILP primary certificate failed")
        independent_gap = abs(
            float(primary_diagnostics["primary_optimum_yuan"])
            - float(independent_diagnostics["primary_optimum"])
        )
        if independent_gap > 0.01:
            raise RuntimeError("LP and independent MILP primary objectives disagree")

    physical = _physical(
        plan["g"], plan["c"], plan["b"], plan["w"], plan["energy"], load, pv
    )
    if not physical["passed"] or abs(float(plan["energy"][-1]) - INITIAL_ENERGY_KWH) > 1e-5:
        raise RuntimeError("cyclic Q1 physical or terminal check failed")

    template_arrays = {
        key: to_template_order(plan[key]) for key in ("g", "c", "b", "w")
    }
    template_arrays.update(
        price=source_price.copy(), load=source_load.copy(), pv=source_pv.copy()
    )
    physical_index_for_template = np.r_[np.arange(1, 144), 0]
    template_state_start = plan["energy"][physical_index_for_template]
    template_state_end = plan["energy"][physical_index_for_template + 1]
    if not np.allclose(to_physical_day(template_arrays["g"]), plan["g"]):
        raise RuntimeError("template inverse rotation failed")
    if not np.allclose(source_price, to_template_order(price)):
        raise RuntimeError("price rotation failed")

    baseline_cost = float(price @ baseline["g"])
    cost = float(price @ plan["g"])
    purchase = float(plan["g"].sum())
    baseline_purchase = float(baseline["g"].sum())
    battery = [
        [
            float(plan["c"][block * 24 : (block + 1) * 24].sum()),
            float(plan["b"][block * 24 : (block + 1) * 24].sum()),
        ]
        for block in range(6)
    ]
    specified = {
        f"{hour:02}:00-{hour:02}:10": float(plan["g"][hour * 6])
        for hour in (10, 12, 14, 16, 18, 20)
    }
    residual = max(
        physical["balance_max_abs_kwh"],
        physical["state_max_abs_kwh"],
        abs(float(plan["energy"][0]) - INITIAL_ENERGY_KWH),
        abs(float(plan["energy"][-1]) - INITIAL_ENERGY_KWH),
    )

    np.savez_compressed(
        out / "arrays.npz",
        source_price=source_price,
        source_load=source_load,
        source_pv=source_pv,
        physical_price=price,
        physical_load=load,
        physical_pv=pv,
        physical_g=plan["g"],
        physical_c=plan["c"],
        physical_b=plan["b"],
        physical_w=plan["w"],
        physical_energy=plan["energy"],
        template_g=template_arrays["g"],
        template_c=template_arrays["c"],
        template_b=template_arrays["b"],
        template_w=template_arrays["w"],
        template_state_start=template_state_start,
        template_state_end=template_state_end,
    )
    with (out / "slots.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "template_row",
                "time_label",
                "source_price_yuan_per_kwh",
                "purchase_kwh",
                "charge_kwh",
                "discharge_kwh",
                "energy_start_kwh",
                "energy_end_kwh",
                "physical_slot_index",
            ]
        )
        for k in range(144):
            writer.writerow(
                [
                    k + 2,
                    labels[k],
                    source_price[k],
                    template_arrays["g"][k],
                    template_arrays["c"][k],
                    template_arrays["b"][k],
                    template_state_start[k],
                    template_state_end[k],
                    int(physical_index_for_template[k]),
                ]
            )

    metrics = {
        "scenario": "Q1",
        "model": "Q1-B" if role == "baseline" else "Q1-M",
        "role": role,
        "seed": seed,
        "time_interpretation": "row label is interval start; same-row price applies",
        "boundary_interpretation": "complete 144-slot cyclic representative day; source final 00:00+1 row is physical 00:00-00:10",
        "source_order": "00:10,...,23:50,00:00+1",
        "physical_order": "00:00,...,23:50",
        "optimized_slots": 0 if role == "baseline" else 144,
        "physical_slots": 144,
        "template_slots": 144,
        "initial_energy_kwh": INITIAL_ENERGY_KWH,
        "terminal_energy_kwh": float(plan["energy"][-1]),
        "purchase_kwh": purchase,
        "cost_yuan": cost,
        "baseline_purchase_kwh": baseline_purchase,
        "baseline_cost_yuan": baseline_cost,
        "saving_yuan": baseline_cost - cost,
        "saving_percent": 100.0 * (baseline_cost - cost) / baseline_cost,
        "charge_kwh": float(plan["c"].sum()),
        "discharge_kwh": float(plan["b"].sum()),
        "surplus_disposal_kwh": float(plan["w"].sum()),
        "battery_four_hour_totals_kwh": battery,
        "specified_intervals_kwh": specified,
        "first_template_slot": {
            "label": labels[0],
            "price_yuan_per_kwh": float(source_price[0]),
            "purchase_kwh": float(template_arrays["g"][0]),
        },
        "last_template_slot": {
            "label": labels[-1],
            "price_yuan_per_kwh": float(source_price[-1]),
            "purchase_kwh": float(template_arrays["g"][-1]),
            "physical_meaning": "00:00-00:10 under representative-day cycle",
        },
        "physical_pass": True,
        "max_balance_state_or_terminal_residual_kwh": float(residual),
        "seeded_repeat_max_abs": repeat_max,
        "independent_milp_primary_cost_gap_yuan": float(independent_gap),
        "primary_diagnostics": primary_diagnostics,
        "independent_diagnostics": independent_diagnostics,
        "human_review_status": "pending",
        "raw_hashes": raw_hashes,
        "created_at": datetime.now().astimezone().isoformat(),
    }
    if not all(sha(path) == expected for path, expected in raw_hashes.items()):
        raise RuntimeError("raw input changed during Q1 computation")
    dump(out / "metrics.json", metrics)
    print(json.dumps(metrics, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", choices=["baseline", "main"], required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    arguments = parser.parse_args()
    compute(arguments.role, arguments.output_dir)

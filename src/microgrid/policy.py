"""Midnight decisions accept past data and a currently issued forecast only."""
from __future__ import annotations
import numpy as np
from src.microgrid.planner import plan_day
from src.microgrid.time_axis import is_planning_row_axis


def interpolate_hourly(hourly_kw, previous_pv_kw):
    values = np.asarray(hourly_kw, dtype=float)
    if values.shape != (24,) or not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("Expected 24 nonnegative hourly PV point forecasts")
    if not np.isfinite(previous_pv_kw) or previous_pv_kw < 0:
        raise ValueError("Invalid last completed interval PV anchor")
    endpoints = np.interp(np.arange(145) / 6, np.arange(25), np.r_[previous_pv_kw, values])
    return (endpoints[:-1] + endpoints[1:]) / 12  # exact integral of linear segment


def s3_energy_for_remaining_planning_slots(
    hourly_kw, previous_pv_kw, issue_slot=0, time_axis="civil_midnight",
):
    """Map an S3 release onto remaining committed slots.

    interpolate_hourly treats the issue clock as t=0 of a 24-hour piecewise-linear
    curve. Civil remaining slots are a prefix of that curve. The 00:00 planning-row
    commitment starts ten minutes later, so slot 1 drops [d 00:00, d 00:10) and the
    last slot holds the 24 h point over [d+1 00:00, d+1 00:10).
    """
    full = interpolate_hourly(hourly_kw, previous_pv_kw)
    remaining = 144 - int(issue_slot)
    if remaining <= 0:
        raise ValueError("No remaining planning slots")
    if not is_planning_row_axis(time_axis) or issue_slot:
        return full[:remaining]
    return np.concatenate([full[1:], [float(np.asarray(hourly_kw, dtype=float)[-1]) / 6.0]])


def midnight_plan(scenario, history_load, history_pv, history_prices,
                  hourly_pv_kw, previous_pv_kw, initial_energy, fixed_prices, seed,
                  *, time_axis="civil_midnight"):
    if scenario not in {"Q2", "Q3", "Q4.2", "Q4.3"}:
        raise ValueError("unsupported annual scenario")
    n = len(history_load)
    if n != len(history_pv) or n != len(history_prices):
        raise ValueError("history lengths differ")
    with_storage = scenario in {"Q3", "Q4.3"}
    if with_storage and hourly_pv_kw is not None and previous_pv_kw is None:
        previous_pv_kw = float(np.asarray(hourly_pv_kw, dtype=float)[0])
    price_hat = (np.asarray(history_prices[-7:]).mean(axis=0) if n and scenario.startswith("Q4")
                 else (np.ones(144) if scenario.startswith("Q4") else np.asarray(fixed_prices, dtype=float).copy()))
    if n == 0:
        if with_storage and hourly_pv_kw is not None:
            load_hat = np.zeros(144)
            pv_hat = s3_energy_for_remaining_planning_slots(
                hourly_pv_kw, previous_pv_kw, 0, time_axis,
            )
            result = plan_day(load_hat, pv_hat, price_hat, initial_energy, seed)
            result.update(load_hat=load_hat, pv_hat=pv_hat, price_hat=price_hat)
            result["diagnostics"].update(
                history_days=0, intraday_revisions=0, pv_release_hour=0,
                load_history_sentinel=True, used_issued_s3=True,
            )
            return result
        return {"g": np.zeros(144), "energy": np.full(145, initial_energy),
                "load_hat": np.zeros(144), "pv_hat": np.zeros(144),
                "price_hat": price_hat.copy(),
                "diagnostics": {"status": "NO_HISTORY_POLICY_SENTINEL", "degraded": False,
                                "history_days": 0, "intraday_revisions": 0}}
    load_hat = np.asarray(history_load[-7:]).mean(axis=0)
    if scenario.startswith("Q4"):
        price_hat = np.asarray(history_prices[-7:]).mean(axis=0)
    else:
        price_hat = np.asarray(fixed_prices, dtype=float).copy()
    pv_hat = (s3_energy_for_remaining_planning_slots(
                hourly_pv_kw, previous_pv_kw, 0, time_axis) if with_storage
              else np.asarray(history_pv[-7:]).mean(axis=0))
    if with_storage:
        result = plan_day(load_hat, pv_hat, price_hat, initial_energy, seed)
    else:
        result = {"g": np.maximum(load_hat - pv_hat, 0), "energy": np.full(145, initial_energy),
                  "diagnostics": {"status": "NO_STORAGE_CLOSED_FORM", "degraded": False}}
    result.update(load_hat=load_hat, pv_hat=pv_hat, price_hat=price_hat)
    result["diagnostics"].update(history_days=min(n, 7), intraday_revisions=0,
                                  pv_release_hour=0 if with_storage else None)
    return result

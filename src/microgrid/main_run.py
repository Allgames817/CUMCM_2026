"""Causal replay, settlement checks and tabular output for Q2 and Q4.2."""
from __future__ import annotations

import os
import random
import sys

import numpy as np

from src.microgrid.data import dump, sha256
from src.microgrid.main_policy import (UPDATED, midnight, readonly, residual_buffer,
                                       revision, source_view)
from src.microgrid.physics import (
    FEEDBACK_TARGET_INVENTORY,
    emergency_events,
    replay_day,
)
from src.microgrid.planner import plan_day
from src.microgrid.policy import s3_energy_for_remaining_planning_slots
from src.microgrid.q2_forecast import FORECAST_POLICIES, V1_7D_SAME_SLOT
from src.microgrid.q4_price import CAUSAL_S4_MEAN7, ORACLE_S4, attach_oracle_prices
from src.microgrid.run import FLOW_KEYS, csv_write, error_metrics, summarize
from src.microgrid.time_axis import (
    TIME_AXIS_ID,
    is_planning_row_axis,
    q3_issue_clock_label,
    q3_release_hour_from_issue_slot,
    q3_update_first_slot_0based,
)


SCENARIOS = ("Q1", "Q2", "Q3", "Q4.2", "Q4.3")
CANDIDATES = ("baseline", "main", "backup", "risk")
EXTRA_SLOT_KEYS = ("g_initial", "g_final", "adjustment_up", "adjustment_down",
    "base_cost", "upward_cost", "downward_refund", "downward_penalty", "adjustment_cost",
    "ordinary_cost", "emergency_cost", "total_cost", "executed_target_energy_end",
    "load_hat_initial", "pv_hat_initial", "price_hat_initial", "buffer_kwh", "active_release_slot")


def model_id(scenario, candidate):
    return scenario.replace(".", "") + "-" + {
        "baseline": "B", "main": "M", "backup": "K", "risk": "R"
    }[candidate]


def jsonable(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return value


def _status(plan):
    diag = plan["diagnostics"]
    return diag.get("policy_status", diag.get("status", "UNKNOWN"))


def _complete_plan(plan):
    result = dict(plan)
    horizon = len(result["g"])
    for key in ("c", "b"):
        result.setdefault(key, np.zeros(horizon))
    result.setdefault("w", np.maximum(result["g"]+result["pv_hat"]-result["load_hat"], 0.))
    for key in ("g", "c", "b", "w", "energy", "load_hat", "pv_hat", "price_hat"):
        result[key] = np.array(result[key], dtype=float, copy=True)
    return result


def _fixed_committed_plan(fixed_plan, local_day, forecast_policy):
    """Replay a previously issued 144-slot commitment without re-optimizing."""
    required = ("g", "targets", "load_hat", "pv_hat", "price_hat")
    missing = [key for key in required if key not in fixed_plan]
    if missing:
        raise ValueError("fixed_plan missing: " + ", ".join(missing))
    g = np.asarray(fixed_plan["g"][local_day], dtype=float)
    targets = np.asarray(fixed_plan["targets"][local_day], dtype=float)
    load_hat = np.asarray(fixed_plan["load_hat"][local_day], dtype=float)
    pv_hat = np.asarray(fixed_plan["pv_hat"][local_day], dtype=float)
    price_hat = np.asarray(fixed_plan["price_hat"][local_day], dtype=float)
    if g.shape != (144,) or targets.shape != (145,):
        raise ValueError("fixed_plan day must have g(144) and targets(145)")
    unbuffered_load = np.asarray(
        fixed_plan.get("load_hat_initial", fixed_plan["load_hat"])[local_day],
        dtype=float,
    )
    unbuffered_pv = np.asarray(
        fixed_plan.get("pv_hat_initial", fixed_plan["pv_hat"])[local_day],
        dtype=float,
    )
    buffer = np.asarray(
        fixed_plan.get("buffer_kwh", np.zeros_like(fixed_plan["g"]))[local_day],
        dtype=float,
    )
    return {
        "g": g.copy(),
        "energy": targets.copy(),
        "load_hat": load_hat.copy(),
        "pv_hat": pv_hat.copy(),
        "price_hat": price_hat.copy(),
        "unbuffered_load_hat": unbuffered_load.copy(),
        "unbuffered_pv_hat": unbuffered_pv.copy(),
        "buffer_kwh": buffer.copy(),
        "diagnostics": {
            "status": "FIXED_COMMITTED_PLAN_REPLAY",
            "degraded": False,
            "policy": "FIXED_COMMITTED_PLAN",
            "horizon_slots": 144,
            "committed_slots": 144,
            "lookahead_available": False,
            "lookahead_billed": False,
            "forecast_policy": forecast_policy,
            "result_usable": True,
        },
    }


def _version(scenario, candidate, day, date, slot, sequence, previous_id,
             plan, full_old_g, full_new_g, actual_energy, *, baseline_cold=False,
             time_axis="civil_midnight"):
    status = _status(plan)
    is_policy = (status in {"NO_HISTORY_POLICY_SENTINEL", "BACKUP_THRESHOLD_POLICY", "BACKUP_THRESHOLD_REVISION"}
                 or plan["diagnostics"].get("fallback_is_policy_only", False))
    if is_planning_row_axis(time_axis):
        from datetime import date as date_cls, timedelta
        next_day = (date_cls.fromisoformat(str(date)) + timedelta(days=1)).isoformat()
        issue = str(date) + q3_issue_clock_label(slot, time_axis)
        valid_end = next_day + "T00:10:00"
        release_hour = q3_release_hour_from_issue_slot(slot, time_axis)
    else:
        issue = str(date)+f"T{slot//6:02}:00:00"
        valid_end = str(date)+"T24:00:00"
        release_hour = slot // 6
    delta = full_new_g-full_old_g if slot else np.zeros(144)
    version_id = model_id(scenario, candidate)+"-"+str(date)+f"-V{sequence}"
    forecast_policy = plan["diagnostics"].get("forecast_policy", V1_7D_SAME_SLOT)
    pv_source = ("S1-representative" if scenario == "Q1" else
                 f"S3-day{day}-release{release_hour}" if scenario in UPDATED else "S2-complete-history-mean7")
    record = {"version_id": version_id, "previous_version_id": previous_id,
        "scenario": scenario, "candidate": candidate, "model": model_id(scenario, candidate),
        "day_index": day, "date": str(date), "issue_slot": slot,
        "issued_at": issue, "valid_start": issue, "valid_end": valid_end,
        "max_observed_end": issue, "input_max_available_at": issue,
        "forecast_source_id": pv_source, "price_source_id": plan["diagnostics"].get(
            "price_mode",
            "S4-complete-history-mean7" if scenario.startswith("Q4") else "S1-fixed-price",
        ),
        "forecast_policy": forecast_policy, "time_axis": time_axis,
        "actual_energy_at_issue": float(actual_energy), "status": status,
        "degraded": bool(plan["diagnostics"].get("degraded", False)),
        "planning_validation_scope": "controller_targets_only" if is_policy else "forecast_physics",
        "old_g": full_old_g.copy(), "new_g": full_new_g.copy(),
        "delta_up": np.maximum(delta, 0.), "delta_down": np.maximum(-delta, 0.),
        "g": plan["g"].copy(), "c": plan["c"].copy(), "b": plan["b"].copy(), "w": plan["w"].copy(),
        "energy": plan["energy"].copy(), "load_hat": plan["load_hat"].copy(),
        "pv_hat": plan["pv_hat"].copy(), "price_hat": plan["price_hat"].copy(),
        "planned_price": plan["price_hat"].copy(), "settlement_price_available_to_policy": False,
        "diagnostics": jsonable(plan["diagnostics"]),
        "original_plan": slot == 0, "cold_start": baseline_cold}
    if "forecast_metadata" in plan:
        record["forecast_metadata"] = jsonable(plan["forecast_metadata"])
    if "lookahead" in plan:
        record["lookahead_not_committed"] = jsonable(plan["lookahead"])
    return jsonable(record)


def _historic_residuals_for_check(source, start_day, forecast_policy):
    """Reconstruct state-independent published means only for isolated checks.

    Production replay starts at day zero and appends actual issued predictions
    only after the full target day matures. The no-history sentinel is excluded.
    """
    records = []
    for day in range(max(1, start_day-28), start_day):
        view = source_view(
            source, day, include_pv_forecast=False, variable_prices=False,
            forecast_policy=forecast_policy,
        )
        plan = midnight(
            "Q2", "main", view, 6000.0, 20260910,
            forecast_policy=forecast_policy,
        )
        prediction = plan["unbuffered_load_hat"]-plan["pv_hat"]
        records.append(readonly(source["load"][day]-source["pv"][day]-prediction))
    return records


def replay(source, scenario, candidate, seed, allowed_updates=(6, 12, 18),
           inventory_reset_feb=None, progress=None, *, start_day=0, end_day=None,
           initial_energy=6000., alpha=.8, forecast_policy=V1_7D_SAME_SLOT,
           time_axis="civil_midnight", price_mode=CAUSAL_S4_MEAN7,
           planning_horizon=None, apply_risk_correction=None,
           feedback_rule=FEEDBACK_TARGET_INVENTORY, discharge_relax_delta=0.0,
           fixed_plan=None):
    """Return arrays, immutable JSON-ready versions, and planning diagnostics.

    ``start_day/end_day`` support isolated validation with legal source history;
    the CLI never uses this diagnostic shortcut for a registered annual run.
    A progress callback receives {kind: 'plan'|'day', record: ...}.
    """
    if scenario not in SCENARIOS or candidate not in CANDIDATES:
        raise ValueError("Unknown scenario/candidate")
    if candidate == "risk" and scenario not in {"Q2", "Q4.2"}:
        raise ValueError("risk candidate is Q2/Q4.2 only")
    if forecast_policy not in FORECAST_POLICIES:
        raise ValueError("Unknown forecast policy")
    if scenario not in {"Q2", "Q4.2"} and forecast_policy != V1_7D_SAME_SLOT:
        raise ValueError("Forecast-policy experiment is Q2/Q4.2 only")
    updates = tuple(sorted(set(int(v) for v in allowed_updates)))
    if any(v not in (6, 12, 18) for v in updates):
        raise ValueError("Only 6/12/18 hour updates are approved")
    if not np.isfinite(initial_energy) or not 1200 <= initial_energy <= 10800:
        raise ValueError("Invalid initial energy")
    if inventory_reset_feb is not None and (scenario == "Q1" or not np.isfinite(inventory_reset_feb)
                                           or not 1200 <= inventory_reset_feb <= 10800):
        raise ValueError("Invalid explicitly diagnostic February inventory reset")
    random.seed(seed)
    np.random.seed(seed)
    np.random.default_rng(seed)  # fixed seed explicitly consumed; no stochastic draws
    if scenario == "Q1":
        dates = np.asarray(["representative_day"])
        indices = [0]
        load = np.asarray(source["q1_load"])[None, :]
        pv = np.asarray(source["q1_pv"])[None, :]
        price = np.asarray(source["fixed_prices"])[None, :]
    else:
        end_day = len(source["dates"]) if end_day is None else end_day
        if not 0 <= start_day < end_day <= len(source["dates"]):
            raise ValueError("Invalid diagnostic day slice")
        indices = list(range(start_day, end_day))
        dates = np.asarray(source["dates"])[indices]
        load = np.asarray(source["load"])[indices]
        pv = np.asarray(source["pv"])[indices]
        price = (np.asarray(source["prices"])[indices] if scenario.startswith("Q4") else
                 np.tile(source["fixed_prices"], (len(indices), 1)))
    count = len(indices)
    for name, values in (("load", load), ("pv", pv), ("price", price)):
        if values.shape != (count, 144) or not np.isfinite(values).all() or (values < 0).any():
            raise ValueError("Invalid actual input: "+name)
    if (price <= 0).any():
        raise ValueError("Nonpositive prices are outside the approved model domain")
    arrays = {key: np.zeros((count, 144)) for key in (*FLOW_KEYS, "load_hat", "pv_hat", "price_hat",
                        "planned_c", "planned_b", "planned_w", *EXTRA_SLOT_KEYS)}
    arrays.update(energy=np.zeros((count,145)), target_energy=np.zeros((count,145)),
        midnight_target_energy=np.zeros((count,145)), load=load.copy(), pv=pv.copy(), price=price.copy(),
        dates=dates.copy(), source_day_indices=np.asarray(indices), inventory_reset_kwh=np.zeros(count))
    if scenario in {"Q2", "Q3", "Q4.3"}:
        arrays["time_axis"] = np.asarray(time_axis)
    versions, diagnostics = [], []
    energy = float(initial_energy)
    residuals = (_historic_residuals_for_check(source, start_day, forecast_policy)
                 if start_day and candidate in {"backup", "risk"}
                 and scenario in {"Q2", "Q4.2"} else [])
    planning_row = is_planning_row_axis(time_axis) and scenario != "Q1"
    update_slots = ({q3_update_first_slot_0based(hour) for hour in updates}
                    if planning_row else {hour * 6 for hour in updates})
    pending_last = None
    prev_residual = None

    def execute_committed_slot(local_day, slot, active_g, active_targets, frozen_load,
                               frozen_price, active_pv, active_c, active_b, active_w,
                               storage, active_release_slot):
        nonlocal energy
        executed = replay_day(
            [load[local_day, slot]], [pv[local_day, slot]], [price[local_day, slot]],
            [active_g[slot]], [energy, active_targets[slot + 1]], energy,
            storage_enabled=storage,
            feedback_rule=feedback_rule,
            discharge_relax_delta=discharge_relax_delta,
        )
        for key in FLOW_KEYS:
            arrays[key][local_day, slot] = executed[key][0]
        energy = float(executed["energy"][-1])
        arrays["energy"][local_day, slot + 1] = energy
        arrays["target_energy"][local_day, slot + 1] = active_targets[slot + 1]
        arrays["executed_target_energy_end"][local_day, slot] = active_targets[slot + 1]
        arrays["load_hat"][local_day, slot] = frozen_load[slot]
        arrays["pv_hat"][local_day, slot] = active_pv[slot]
        arrays["price_hat"][local_day, slot] = frozen_price[slot]
        arrays["planned_c"][local_day, slot] = active_c[slot]
        arrays["planned_b"][local_day, slot] = active_b[slot]
        arrays["planned_w"][local_day, slot] = active_w[slot]
        arrays["active_release_slot"][local_day, slot] = active_release_slot

    def finalize_day(local_day, original_g, day, date, risk_diag_index=None):
        arrays["g_final"][local_day] = arrays["g"][local_day]
        p = price[local_day]
        arrays["base_cost"][local_day] = p * original_g
        arrays["upward_cost"][local_day] = 1.5 * p * arrays["adjustment_up"][local_day]
        arrays["downward_refund"][local_day] = -p * arrays["adjustment_down"][local_day]
        arrays["downward_penalty"][local_day] = .5 * p * arrays["adjustment_down"][local_day]
        arrays["adjustment_cost"][local_day] = sum(
            arrays[key][local_day]
            for key in ("upward_cost", "downward_refund", "downward_penalty")
        )
        arrays["ordinary_cost"][local_day] = (
            arrays["base_cost"][local_day] + arrays["adjustment_cost"][local_day]
        )
        arrays["emergency_cost"][local_day] = 5 * p * arrays["u"][local_day]
        arrays["total_cost"][local_day] = (
            arrays["ordinary_cost"][local_day] + arrays["emergency_cost"][local_day]
        )
        if candidate == "risk" and risk_diag_index is not None:
            diagnostics[risk_diag_index]["actual_end_energy_kwh"] = energy
            diagnostics[risk_diag_index]["lookahead_discarded_at_next_midnight"] = True
        if progress:
            progress({"kind": "day", "record": {
                "day_index": day, "date": str(date), "days": count,
                "completed_days": local_day + 1,
                "total_cost_yuan": float(arrays["total_cost"][local_day].sum()),
            }})

    for local_day, (day, date) in enumerate(zip(indices, dates)):
        if inventory_reset_feb is not None and str(date) == "2025-02-01":
            arrays["inventory_reset_kwh"][local_day] = float(inventory_reset_feb-energy)
            energy = float(inventory_reset_feb)
        if planning_row and prev_residual is not None:
            residual_vector, residual_day = prev_residual
            if residual_day > 0 and scenario in {"Q2", "Q4.2"}:
                residuals.append(readonly(residual_vector))
                residuals = residuals[-28:]
            prev_residual = None
        if scenario == "Q1":
            if candidate == "baseline":
                plan = {"g": np.maximum(load[0]-pv[0], 0.), "energy": np.full(145, initial_energy),
                    "load_hat": load[0], "pv_hat": pv[0], "price_hat": price[0],
                    "diagnostics": {"status":"Q1_NO_STORAGE_CLOSED_FORM", "degraded":False}}
            else:
                plan = plan_day(load[0], pv[0], price[0], initial_energy, seed,
                                terminal_energy=6000., method="milp" if candidate == "backup" else "lp")
                plan.update(load_hat=load[0], pv_hat=pv[0], price_hat=price[0])
        else:
            view_axis = time_axis if scenario in {"Q2", "Q3", "Q4.2", "Q4.3"} else "civil_midnight"
            view = source_view(
                source, day, include_pv_forecast=scenario in UPDATED,
                variable_prices=scenario.startswith("Q4"),
                forecast_policy=forecast_policy,
                time_axis=view_axis,
            )
            if scenario.startswith("Q4") and price_mode == ORACLE_S4:
                attach_oracle_prices(view, source, day)
            if fixed_plan is not None:
                plan = _fixed_committed_plan(fixed_plan, local_day, forecast_policy)
            else:
                plan = midnight(
                    scenario, candidate, view,
                    energy, seed, residuals, alpha=alpha,
                    forecast_policy=forecast_policy,
                    price_mode=price_mode,
                    planning_horizon=planning_horizon,
                    apply_risk_correction=apply_risk_correction,
                )
        plan = _complete_plan(plan)
        original_g = plan["g"].copy()
        active_g = original_g.copy()
        frozen_load, frozen_price = plan["load_hat"].copy(), plan["price_hat"].copy()
        unbuffered = plan.get("unbuffered_load_hat", frozen_load).copy()
        unbuffered_pv = plan.get("unbuffered_pv_hat", plan["pv_hat"]).copy()
        original_pv, active_pv = plan["pv_hat"].copy(), plan["pv_hat"].copy()
        original_targets = plan["energy"].copy()
        active_targets = plan["energy"].copy()
        active_c, active_b, active_w = [plan[k].copy() for k in ("c", "b", "w")]
        arrays["target_energy"][local_day, 0] = plan["energy"][0]
        arrays["midnight_target_energy"][local_day] = original_targets
        arrays["g_initial"][local_day] = original_g
        arrays["load_hat_initial"][local_day] = unbuffered
        arrays["pv_hat_initial"][local_day] = unbuffered_pv
        arrays["price_hat_initial"][local_day] = frozen_price
        arrays["buffer_kwh"][local_day] = plan.get("buffer_kwh", np.zeros(144))
        sequence, previous_id = 0, None
        def record_plan(current, slot, old_g, new_g):
            nonlocal sequence, previous_id
            record = _version(scenario, candidate, day, date, slot, sequence, previous_id,
                              current, old_g, new_g, energy, baseline_cold=scenario != "Q1" and day == 0,
                              time_axis=time_axis)
            versions.append(record)
            diag = {**jsonable(current["diagnostics"]), "date":str(date), "day_index":day,
                "issued_at":record["issued_at"], "issue_slot":slot, "max_observed_end":record["max_observed_end"],
                "model":model_id(scenario,candidate), "version_id":record["version_id"],
                "status":record["status"], "planning_validation_scope":record["planning_validation_scope"],
                "time_axis": time_axis}
            diagnostics.append(diag)
            if progress:
                progress({"kind":"plan", "record":record, "diagnostics":diag})
            sequence += 1
            previous_id = record["version_id"]
        record_plan(plan, 0, original_g, original_g)
        risk_diag_index = len(diagnostics) - 1
        if planning_row and pending_last is not None:
            execute_committed_slot(
                pending_last["local_day"], pending_last["slot"], pending_last["active_g"],
                pending_last["active_targets"], pending_last["frozen_load"],
                pending_last["frozen_price"], pending_last["active_pv"],
                pending_last["active_c"], pending_last["active_b"], pending_last["active_w"],
                pending_last["storage"], pending_last["active_release_slot"],
            )
            finalize_day(*pending_last["finalize_args"])
            pending_last = None
        arrays["energy"][local_day, 0] = energy
        if scenario == "Q1":
            if not plan["diagnostics"].get("result_usable", True):
                raise RuntimeError("Q1 optimization unavailable; retained diagnostic plan is not a usable result")
            # Q1 deterministically executes the certified plan. It has no u variable.
            for key in ("g", "c", "b", "w"):
                arrays[key][local_day] = plan[key]
            arrays["u"][local_day] = 0.
            arrays["energy"][local_day] = plan["energy"]
            arrays["target_energy"][local_day] = plan["energy"]
            arrays["executed_target_energy_end"][local_day] = plan["energy"][1:]
            for key in ("load_hat", "pv_hat", "price_hat"):
                arrays[key][local_day] = plan[key]
            for key in ("c", "b", "w"):
                arrays["planned_"+key][local_day] = plan[key]
            energy = float(plan["energy"][-1])
            finalize_day(local_day, original_g, day, date)
        else:
            storage = candidate != "baseline" or scenario in UPDATED
            active_release_slot = 0
            last_executed = 142 if planning_row else 143
            for slot in range(last_executed + 1):
                if (scenario in UPDATED and candidate != "baseline"
                    and slot in update_slots
                    and (planning_row or day > 0)):
                    view = source_view(
                        source, day, slot, variable_prices=scenario.startswith("Q4"),
                        time_axis=time_axis,
                    )
                    new_pv = s3_energy_for_remaining_planning_slots(
                        view["hourly_pv_kw"], view["previous_pv_kw"], slot, time_axis,
                    )
                    old_g = active_g.copy()
                    changed_plan = _complete_plan(revision(candidate, frozen_load[slot:], frozen_price[slot:],
                        new_pv, active_pv[slot:], active_g[slot:], original_targets[slot:], energy, seed))
                    active_g[slot:] = changed_plan["g"]
                    active_targets[slot:] = changed_plan["energy"]
                    active_c[slot:], active_b[slot:], active_w[slot:] = [changed_plan[k] for k in ("c", "b", "w")]
                    active_pv[slot:] = new_pv  # every allowed release becomes the backup reference
                    delta = active_g-old_g
                    arrays["adjustment_up"][local_day] += np.maximum(delta, 0.)
                    arrays["adjustment_down"][local_day] += np.maximum(-delta, 0.)
                    record_plan(changed_plan, slot, old_g, active_g)
                    active_release_slot = slot
                execute_committed_slot(
                    local_day, slot, active_g, active_targets, frozen_load, frozen_price,
                    active_pv, active_c, active_b, active_w, storage, active_release_slot,
                )
            if not planning_row and day > 0 and scenario in {"Q2", "Q4.2"}:
                residuals.append(readonly(
                    load[local_day]-pv[local_day]-(unbuffered-unbuffered_pv)
                ))
                residuals = residuals[-28:]
            if planning_row and scenario in {"Q2", "Q4.2"}:
                prev_residual = (
                    load[local_day] - pv[local_day] - (unbuffered - unbuffered_pv),
                    day,
                )
            if planning_row:
                pending_last = {
                    "local_day": local_day, "slot": 143, "active_g": active_g,
                    "active_targets": active_targets, "frozen_load": frozen_load,
                    "frozen_price": frozen_price, "active_pv": active_pv,
                    "active_c": active_c, "active_b": active_b, "active_w": active_w,
                    "storage": storage, "active_release_slot": active_release_slot,
                    "finalize_args": (local_day, original_g, day, date, risk_diag_index),
                }
            else:
                finalize_day(local_day, original_g, day, date, risk_diag_index)
    if pending_last is not None:
        execute_committed_slot(
            pending_last["local_day"], pending_last["slot"], pending_last["active_g"],
            pending_last["active_targets"], pending_last["frozen_load"],
            pending_last["frozen_price"], pending_last["active_pv"],
            pending_last["active_c"], pending_last["active_b"], pending_last["active_w"],
            pending_last["storage"], pending_last["active_release_slot"],
        )
        finalize_day(*pending_last["finalize_args"])
    return arrays, versions, diagnostics


def summarize_core(arrays, start=0):
    result = summarize(arrays, start)
    for field, key in (("base_cost_yuan","base_cost"), ("initial_cost_yuan","base_cost"),
        ("ordinary_cost_yuan","ordinary_cost"), ("adjustment_cost_yuan","adjustment_cost"),
        ("upward_cost_yuan","upward_cost"), ("downward_refund_yuan","downward_refund"),
        ("downward_penalty_yuan","downward_penalty"), ("emergency_cost_yuan","emergency_cost"),
        ("total_cost_yuan","total_cost"), ("upward_revision_kwh","adjustment_up"),
        ("downward_revision_kwh","adjustment_down")):
        result[field] = float(arrays[key][start:].sum())
    result["initial_ordinary_kwh"] = float(arrays["g_initial"][start:].sum())
    result["path_penalty_yuan"] = float(np.sum(.5*arrays["price"][start:]*(arrays["adjustment_up"][start:]+arrays["adjustment_down"][start:])))
    g, initial, up, down, p = [arrays[key][start:] for key in ("g", "g_initial", "adjustment_up", "adjustment_down", "price")]
    result["ledger_residuals"] = {
        "version_telescope_kwh":float(np.max(np.abs(g-initial-up+down))),
        "ordinary_path_identity_yuan":float(np.max(np.abs(arrays["ordinary_cost"][start:]-(p*g+.5*p*(up+down))))),
        "total_cost_identity_yuan":float(np.max(np.abs(arrays["total_cost"][start:]-arrays["ordinary_cost"][start:]-5*p*arrays["u"][start:])))}
    energy = arrays["energy"][start:]
    reset = arrays["inventory_reset_kwh"][start:]
    continuity = energy[1:,0]-energy[:-1,-1]
    unexplained = continuity-reset[1:]
    result["max_residuals_kwh"]["cross_day_continuity"] = float(np.max(np.abs(unexplained))) if len(unexplained) else 0.
    total_delta = float(np.sum(energy[:,-1]-energy[:,0]))
    conservation = float(sum(arrays[k][start:].sum()*sign for k,sign in (("g",1),("u",1),("pv",1),("load",-1),("w",-1)))
                         -result["storage_loss_kwh"]-total_delta)
    result["whole_interval_conservation_error_kwh"] = abs(conservation)
    result["inventory_intervention_kwh"] = float(reset.sum())
    result["inventory_intervention_events"] = int(np.count_nonzero(reset))
    result["inventory_intervention_is_diagnostic_not_purchase"] = bool(np.count_nonzero(reset))
    result["physical_pass"] = (max(result["max_residuals_kwh"].values()) <= 1e-5 and
                               abs(conservation) <= 1e-5 and result["nonfinite_values"] == 0)
    result["ledger_pass"] = bool(result["ledger_residuals"]["version_telescope_kwh"] <= 1e-5 and
        max(result["ledger_residuals"].values()) <= .01)
    result["emergency_event_count"] = sum(len(emergency_events(u)["events"]) for u in arrays["u"][start:])
    result["emergency_positive_slot_count"] = int(np.count_nonzero(arrays["u"][start:] > 1e-5))
    return result


def _daily_rows(arrays, diagnostics, scenario):
    rows = []
    for day, date in enumerate(arrays["dates"]):
        row = {"date":str(date), "evaluation":scenario == "Q1" or str(date) >= "2025-02-01"}
        for field, key in (("ordinary_kwh","g"),("initial_ordinary_kwh","g_initial"),("emergency_kwh","u"),
            ("charge_kwh","c"),("discharge_kwh","b"),("surplus_kwh","w"),
            ("base_cost_yuan","base_cost"),("ordinary_cost_yuan","ordinary_cost"),
            ("emergency_cost_yuan","emergency_cost"),("adjustment_cost_yuan","adjustment_cost"),
            ("upward_cost_yuan","upward_cost"),("downward_refund_yuan","downward_refund"),
            ("downward_penalty_yuan","downward_penalty"),("total_cost_yuan","total_cost")):
            row[field] = float(arrays[key][day].sum())
        plans = [d for d in diagnostics if d["date"] == str(date)]
        row.update(energy_start_kwh=float(arrays["energy"][day,0]), energy_end_kwh=float(arrays["energy"][day,-1]),
            degraded=any(d.get("degraded",False) for d in plans), planning_events=len(plans),
            revisions=sum(d["issue_slot"]>0 for d in plans), inventory_reset_kwh=float(arrays["inventory_reset_kwh"][day]))
        rows.append(row)
    return rows


def export_tables(destination, arrays, start, scenario, *, time_axis="civil_midnight"):
    from datetime import date as date_cls
    from src.microgrid.time_axis import (
        TIME_AXIS_ID, calendar_four_hour_contributions, interval_clock_label, planning_slot,
    )
    if "time_axis" in arrays:
        time_axis = str(np.asarray(arrays["time_axis"]).item())
    slots, events, table1, table2 = [], [], [], []
    planning = time_axis == TIME_AXIS_ID
    for day, date in enumerate(arrays["dates"]):
        row_date = date_cls.fromisoformat(str(date)) if scenario != "Q1" else None
        for slot in range(144):
            if planning and row_date is not None:
                interval = planning_slot(row_date, slot + 1)
                start_label, end_label = interval_clock_label(interval, row_date)
                issued = str(date) + q3_issue_clock_label(
                    int(arrays["active_release_slot"][day, slot]), time_axis,
                )
            else:
                start_label = f"{slot//6:02}:{slot%6*10:02}"
                end_label = f"{(slot+1)//6:02}:{(slot+1)%6*10:02}"
                issued = str(date)+f"T{int(arrays['active_release_slot'][day,slot])//6:02}:00:00"
            slots.append({"date":str(date), "slot":slot+1, "start":start_label,
                "end":end_label, "issued_at":issued,
                **{k:float(arrays[k][day,slot]) for k in (*FLOW_KEYS,"load","pv","price","load_hat","pv_hat","price_hat",
                        "planned_c","planned_b","planned_w",*EXTRA_SLOT_KEYS)},
                "energy_start":float(arrays["energy"][day,slot]), "energy_end":float(arrays["energy"][day,slot+1]),
                "target_energy_end":float(arrays["executed_target_energy_end"][day,slot])})
        for event in emergency_events(arrays["u"][day])["events"]:
            first, last = event["slot_start"], event["slot_end_exclusive"]
            if planning and row_date is not None:
                start_label, _ = interval_clock_label(planning_slot(row_date, first + 1), row_date)
                _, end_label = interval_clock_label(planning_slot(row_date, last), row_date)
            else:
                start_label = f"{first//6:02}:{first%6*10:02}"
                end_label = f"{last//6:02}:{last%6*10:02}"
            events.append({"date":str(date),"evaluation":day>=start,"first_slot":first+1,"last_slot":last,
                "start":start_label,"end":end_label,
                "emergency_kwh":event["energy"],"cost_yuan":float(arrays["emergency_cost"][day,first:last].sum())})
        if day < start:
            continue
        if planning:
            hour_index = {h: h * 6 - 1 for h in (10, 12, 14, 16, 18, 20)}
        else:
            hour_index = {h: h * 6 for h in (10, 12, 14, 16, 18, 20)}
        table1.append({"date":str(date), **{f"{h:02}:00-{h:02}:10_kwh":float(arrays["g"][day,hour_index[h]]+arrays["u"][day,hour_index[h]]) for h in (10,12,14,16,18,20)},
            "total_purchase_kwh":float(arrays["g"][day].sum()+arrays["u"][day].sum()),
            "total_cost_yuan":float(arrays["total_cost"][day].sum())})
        for direction in ("c","b"):
            if planning:
                blocks = {}
                for block in range(6):
                    total = 0.0
                    for row_offset, slot_index in calendar_four_hour_contributions(block):
                        src = day + row_offset
                        if src < 0:
                            continue
                        total += float(arrays[direction][src, slot_index])
                    hour = block * 4
                    blocks[f"{hour:02}-{hour+4:02}_kwh"] = total
                energy_start = float(arrays["energy"][day - 1, 143]) if day > 0 else float(arrays["energy"][day, 0])
                energy_end = float(arrays["energy"][day, 143])
            else:
                blocks = {f"{h:02}-{h+4:02}_kwh":float(arrays[direction][day,h*6:(h+4)*6].sum()) for h in range(0,24,4)}
                energy_start = float(arrays["energy"][day,0])
                energy_end = float(arrays["energy"][day,-1])
            table2.append({"date":str(date),"direction":"charge" if direction=="c" else "discharge",
                **blocks, "energy_start_kwh":energy_start,"energy_end_kwh":energy_end})
    csv_write(destination/"slots.csv", slots)
    csv_write(destination/"events.csv", events, ["date","evaluation","first_slot","last_slot","start","end","emergency_kwh","cost_yuan"])
    csv_write(destination/"table1.csv", table1)
    csv_write(destination/"table2.csv", table2)
    dump(destination/"output_checks.json", {"slot_rows":len(slots),"evaluation_days":len(table1),"table2_rows":len(table2),
        "emergency_events_evaluation":sum(e["evaluation"] for e in events),
        "original_and_final_ordinary_equal":bool(np.array_equal(arrays["g_initial"],arrays["g"])),
        "adjustment_cost_yuan":float(arrays["adjustment_cost"][start:].sum()),
        "time_axis": time_axis,
        "full_precision":True,"template_status":"numeric sources produced; workbook export separately registered"})


def peak_memory():
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        class MemoryCounters(ctypes.Structure):
            _fields_ = [("cb",wintypes.DWORD),("PageFaultCount",wintypes.DWORD)]+[(name,ctypes.c_size_t) for name in (
                "PeakWorkingSetSize","WorkingSetSize","QuotaPeakPagedPoolUsage","QuotaPagedPoolUsage",
                "QuotaPeakNonPagedPoolUsage","QuotaNonPagedPoolUsage","PagefileUsage","PeakPagefileUsage")]
        data = MemoryCounters()
        data.cb = ctypes.sizeof(data)
        kernel = ctypes.WinDLL("kernel32",use_last_error=True)
        psapi = ctypes.WinDLL("psapi",use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE,ctypes.POINTER(MemoryCounters),wintypes.DWORD]
        if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(),ctypes.byref(data),data.cb):
            raise ctypes.WinError(ctypes.get_last_error())
        return {"peak_memory_bytes":int(data.PeakWorkingSetSize),"peak_memory_measurement":"Windows GetProcessMemoryInfo PeakWorkingSetSize"}
    import resource
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {"peak_memory_bytes":int(value if sys.platform == "darwin" else value*1024),"peak_memory_measurement":"OS getrusage ru_maxrss"}

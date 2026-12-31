"""Approved main/backup decisions; only sliced, currently legal inputs enter here."""
from __future__ import annotations

import math
import numpy as np

from src.microgrid.policy import midnight_plan
from src.microgrid.planner import plan_day
from src.microgrid.q2_forecast import (
    V1_7D_SAME_SLOT,
    V2_WEEKDAY4W_LOAD_PV7D,
    issue_point_forecast,
)
from src.microgrid.q4_price import (
    CAUSAL_S4_MEAN7,
    CAUSAL_S4_WEEKDAY4W,
    planning_price_144,
    planning_price_288,
)
from src.microgrid.time_axis import (
    last_completed_pv_anchor_index,
    q3_approved_issue_slots_0based,
    q3_issue_clock_label,
    q3_s3_release_index,
)


ANNUAL = {"Q2", "Q3", "Q4.2", "Q4.3"}
UPDATED = {"Q3", "Q4.3"}


def readonly(values):
    result = np.array(values, dtype=float, copy=True)
    result.flags.writeable = False
    return result


def readonly_labels(values):
    result = np.array(values, dtype=str, copy=True)
    result.flags.writeable = False
    return result


def source_view(source, day, issue_slot=0, *, include_pv_forecast=True, variable_prices=True,
                forecast_policy=V1_7D_SAME_SLOT, time_axis="civil_midnight"):
    """Return owned read-only historical slices and the currently issued PV row.

    No current/future actual day is returned. The sole intraday actual datum is
    the PV anchor of the slot which has already ended at the release boundary.
    """
    if issue_slot not in q3_approved_issue_slots_0based(time_axis):
        raise ValueError("Only the four approved publication boundaries are valid")
    count = len(source["dates"])
    if not 0 <= day < count:
        raise ValueError("Invalid source day")
    history_days = 28 if forecast_policy == V2_WEEKDAY4W_LOAD_PV7D else 7
    history_start = max(0, day-history_days)
    result = {"history_" + key: readonly(source[key][history_start:day])
              for key in ("load", "pv")}
    result["history_dates"] = readonly_labels(np.asarray(source["dates"])[history_start:day])
    result["history_day_indices"] = readonly(np.arange(history_start, day))
    result["issue_day_index"] = day
    result["issue_date"] = str(source["dates"][day])
    result["issue_clock"] = q3_issue_clock_label(issue_slot, time_axis)
    result["issue_slot"] = int(issue_slot)
    result["time_axis"] = time_axis
    result["fixed_prices"] = readonly(source["fixed_prices"])
    result["history_prices"] = (readonly(source["prices"][history_start:day]) if variable_prices else
                                 readonly(np.tile(result["fixed_prices"], (day-history_start, 1))))
    if not include_pv_forecast:
        return result
    result["hourly_pv_kw"] = readonly(source["forecast_hourly_kw"][day, q3_s3_release_index(issue_slot, time_axis)])
    anchor = last_completed_pv_anchor_index(day, issue_slot, time_axis)
    if anchor is None:
        result["previous_pv_kw"] = float(result["hourly_pv_kw"][0])
    else:
        result["previous_pv_kw"] = float(source["pv_kw"][anchor[0], anchor[1]])
    return result


def residual_buffer(residuals, *, alpha=.8, window=28, minimum=7):
    """Nearest-rank quantile of already matured, published unbuffered errors."""
    values, samples = residual_quantile(
        residuals, alpha=alpha, window=window, minimum=minimum
    )
    return np.maximum(0.0, values), samples


def residual_quantile(residuals, *, alpha=.8, window=28, minimum=7):
    """Unclipped nearest-rank quantile of matured issued-forecast residuals."""
    if not 0 < alpha <= 1:
        raise ValueError("alpha must lie in (0, 1]")
    if window < 1 or minimum < 1 or minimum > window:
        raise ValueError("invalid residual window/minimum")
    available = list(residuals)[-window:]
    if len(available) < minimum:
        return np.zeros(144), len(available)
    values = np.asarray(available, dtype=float)
    if values.shape != (len(available), 144) or not np.isfinite(values).all():
        raise ValueError("Invalid mature residual pool")
    rank = math.ceil(alpha*len(available))-1
    return np.sort(values, axis=0)[rank].copy(), len(available)


def _risk_rolling_plan(view, initial_energy, seed, residuals, alpha, forecast_policy,
                       scenario="Q2", price_mode=CAUSAL_S4_MEAN7, *,
                       horizon_slots=288, apply_risk_correction=True):
    """Create a causal rolling plan and expose only its first committed day.

    Production Q2-R / Q42-R keep the defaults ``horizon_slots=288`` and
    ``apply_risk_correction=True``.  Experimental 24h/r=0 ablations pass the
    extra kwargs; they must not become the production default.
    """
    if horizon_slots not in (144, 288):
        raise ValueError("horizon_slots must be 144 or 288")
    history_load = view["history_load"]
    history_pv = view["history_pv"]
    if len(history_load) == 0:
        result = midnight_plan(
            scenario, history_load, history_pv, view["history_prices"],
            None, None, initial_energy, view["fixed_prices"], seed,
            time_axis=view.get("time_axis", "civil_midnight"),
        )
        result.update(
            unbuffered_load_hat=result["load_hat"].copy(),
            unbuffered_pv_hat=result["pv_hat"].copy(),
            buffer_kwh=np.zeros(144),
        )
        result["diagnostics"].update(
            residual_samples=0, residual_quantile_enabled=False,
            residual_quantile_alpha=alpha, horizon_slots=144,
            committed_slots=144, lookahead_available=False,
            forecast_policy=forecast_policy,
        )
        if forecast_policy == V2_WEEKDAY4W_LOAD_PV7D:
            result["forecast_metadata"] = {
                "current_day": issue_point_forecast(view, forecast_policy)["metadata"],
                "lookahead_day": issue_point_forecast(
                    view, forecast_policy, target_offset=1
                )["metadata"],
            }
        return result

    if forecast_policy == V2_WEEKDAY4W_LOAD_PV7D:
        current = issue_point_forecast(view, forecast_policy)
        lookahead = issue_point_forecast(view, forecast_policy, target_offset=1)
        load_point, pv_point = current["load_hat"], current["pv_hat"]
        lookahead_load_point = lookahead["load_hat"]
        lookahead_pv_point = lookahead["pv_hat"]
    else:
        load_point = np.asarray(history_load, dtype=float).mean(axis=0)
        pv_point = np.asarray(history_pv, dtype=float).mean(axis=0)
        lookahead_load_point, lookahead_pv_point = load_point, pv_point
        current = lookahead = None
    correction, samples = residual_quantile(residuals, alpha=alpha)
    if not apply_risk_correction:
        correction = np.zeros(144)
    risk_net = load_point - pv_point + correction
    lookahead_risk_net = lookahead_load_point - lookahead_pv_point + correction
    # plan_day depends only on load-PV. This nonnegative decomposition preserves
    # the signed risk-adjusted net load without clipping a negative quantile.
    risk_load = np.maximum(risk_net, 0.0)
    risk_pv = np.maximum(-risk_net, 0.0)
    lookahead_risk_load = np.maximum(lookahead_risk_net, 0.0)
    lookahead_risk_pv = np.maximum(-lookahead_risk_net, 0.0)
    if horizon_slots == 144:
        price_day, price_meta = planning_price_144(
            view, scenario=scenario, price_mode=price_mode
        )
        plan_day_result = plan_day(risk_load, risk_pv, price_day, initial_energy, seed)
        result = {
            key: np.asarray(plan_day_result[key]).copy()
            for key in ("g", "c", "b", "w")
        }
        result["energy"] = np.asarray(plan_day_result["energy"]).copy()
        result.update(
            load_hat=risk_load.copy(), pv_hat=risk_pv.copy(),
            price_hat=price_day.copy(),
            unbuffered_load_hat=load_point.copy(),
            unbuffered_pv_hat=pv_point.copy(),
            buffer_kwh=correction.copy(),
            diagnostics=plan_day_result["diagnostics"],
        )
        if current is not None:
            result["forecast_metadata"] = {"current_day": current["metadata"]}
        result["diagnostics"].update(
            policy=(
                "Q2_EXP_RISK_CORRECTED_24H" if apply_risk_correction
                else "Q2_EXP_POINT_24H"
            ),
            history_days=len(history_load), residual_samples=samples,
            residual_quantile_enabled=bool(apply_risk_correction and samples >= 7),
            residual_quantile_alpha=alpha,
            residual_quantile_definition="nearest_rank_ceil_alpha_n_unclipped",
            residual_minimum_samples=7, residual_window_days=28,
            residual_forced_zero=not apply_risk_correction,
            horizon_slots=144, committed_slots=144,
            lookahead_available=False,
            price_mode=price_mode if scenario.startswith("Q4") else "S1_fixed",
            price_source=price_meta,
            planned_first_day_end_energy_kwh=float(plan_day_result["energy"][144]),
            planned_horizon_end_energy_kwh=float(plan_day_result["energy"][144]),
            lookahead_billed=False, lookahead_exported=False,
            forecast_policy=forecast_policy,
            residual_forecast_policy=forecast_policy,
        )
        return result
    price_288, price_meta = planning_price_288(
        view, scenario=scenario, price_mode=price_mode
    )
    price_day = price_288[:144]
    plan_288 = plan_day(
        np.concatenate((risk_load, lookahead_risk_load)),
        np.concatenate((risk_pv, lookahead_risk_pv)),
        price_288, initial_energy, seed,
    )
    result = {
        key: np.asarray(plan_288[key])[:144].copy()
        for key in ("g", "c", "b", "w")
    }
    result["energy"] = np.asarray(plan_288["energy"])[:145].copy()
    result.update(
        load_hat=risk_load.copy(), pv_hat=risk_pv.copy(),
        price_hat=price_day.copy(),
        unbuffered_load_hat=load_point.copy(),
        unbuffered_pv_hat=pv_point.copy(),
        buffer_kwh=correction.copy(),
        lookahead={
            "g": np.asarray(plan_288["g"])[144:].copy(),
            "c": np.asarray(plan_288["c"])[144:].copy(),
            "b": np.asarray(plan_288["b"])[144:].copy(),
            "w": np.asarray(plan_288["w"])[144:].copy(),
            "energy": np.asarray(plan_288["energy"])[144:].copy(),
            "load_hat": lookahead_risk_load.copy(),
            "pv_hat": lookahead_risk_pv.copy(),
            "price_hat": price_288[144:].copy(),
            "point_load_hat": lookahead_load_point.copy(),
            "point_pv_hat": lookahead_pv_point.copy(),
        },
        diagnostics=plan_288["diagnostics"],
    )
    if current is not None:
        result["forecast_metadata"] = {
            "current_day": current["metadata"],
            "lookahead_day": lookahead["metadata"],
        }
    result["diagnostics"].update(
        policy=(
            "Q2_R_RISK_CORRECTED_48H_ROLLING" if apply_risk_correction
            else "Q2_EXP_POINT_48H_ROLLING"
        ),
        history_days=len(history_load), residual_samples=samples,
        residual_quantile_enabled=bool(apply_risk_correction and samples >= 7),
        residual_quantile_alpha=alpha,
        residual_quantile_definition="nearest_rank_ceil_alpha_n_unclipped",
        residual_minimum_samples=7, residual_window_days=28,
        horizon_slots=288, committed_slots=144,
        lookahead_available=True,
        tariff_288=(
            "repeat_known_fixed_144_slot_tariff_twice" if scenario == "Q2"
            else "target_weekday4_weighted_not_copied" if price_mode == CAUSAL_S4_WEEKDAY4W
            else "repeat_causal_or_mode_144_slot_price_twice"
        ),
        price_mode=price_mode if scenario.startswith("Q4") else "S1_fixed",
        price_source=price_meta,
        planned_first_day_end_energy_kwh=float(plan_288["energy"][144]),
        planned_horizon_end_energy_kwh=float(plan_288["energy"][288]),
        lookahead_billed=False, lookahead_exported=False,
        forecast_policy=forecast_policy,
        residual_forecast_policy=forecast_policy,
    )
    if not apply_risk_correction:
        result["diagnostics"]["residual_forced_zero"] = True
    return result


def midnight(scenario, candidate, view, initial_energy, seed, residuals=(), *, alpha=.8,
             forecast_policy=V1_7D_SAME_SLOT, price_mode=CAUSAL_S4_MEAN7,
             planning_horizon=None, apply_risk_correction=None):
    """Build the original commitment without exposing current-day actuals."""
    if scenario not in ANNUAL or candidate not in {"baseline", "main", "backup", "risk"}:
        raise ValueError("Unsupported annual model")
    use_rolling = candidate == "risk" or (
        scenario in {"Q2", "Q4.2"} and planning_horizon == 288
    )
    if use_rolling:
        if candidate == "risk" and scenario not in {"Q2", "Q4.2"}:
            raise ValueError("risk candidate is Q2/Q4.2 only")
        horizon = 288 if planning_horizon is None else int(planning_horizon)
        risk_on = candidate == "risk" if apply_risk_correction is None else bool(
            apply_risk_correction
        )
        return _risk_rolling_plan(
            view, initial_energy, seed, residuals, alpha, forecast_policy,
            scenario=scenario, price_mode=price_mode,
            horizon_slots=horizon, apply_risk_correction=risk_on,
        )
    history_prices = (view["history_prices"] if scenario.startswith("Q4") else
                      np.tile(view["fixed_prices"], (len(view["history_load"]), 1)))
    common = (scenario, view["history_load"], view["history_pv"], history_prices,
              view["hourly_pv_kw"] if scenario in UPDATED else None,
              view["previous_pv_kw"] if scenario in UPDATED else None,
              initial_energy, view["fixed_prices"], seed)
    plan_kwargs = {"time_axis": view.get("time_axis", "civil_midnight")}
    if scenario in {"Q2", "Q4.2"} and forecast_policy == V2_WEEKDAY4W_LOAD_PV7D:
        issued = issue_point_forecast(view, forecast_policy)
        price_hat, price_meta = planning_price_144(
            view, scenario=scenario, price_mode=price_mode
        )
        if len(view["history_load"]) == 0:
            result = midnight_plan(*common, **plan_kwargs)
            result["unbuffered_load_hat"] = result["load_hat"].copy()
            result["buffer_kwh"] = np.zeros(144)
            result["forecast_metadata"] = {"current_day": issued["metadata"]}
            result["diagnostics"].update(
                residual_samples=0, residual_buffer_enabled=False,
                forecast_policy=forecast_policy,
                price_mode=price_mode if scenario.startswith("Q4") else "S1_fixed",
                price_source=price_meta,
            )
            return result
        load_hat, pv_hat = issued["load_hat"], issued["pv_hat"]
        if candidate == "baseline":
            result = {
                "g": np.maximum(load_hat-pv_hat, 0.0),
                "energy": np.full(145, initial_energy),
                "diagnostics": {
                    "status": "NO_STORAGE_CLOSED_FORM",
                    "degraded": False,
                },
            }
        else:
            result = plan_day(
                load_hat, pv_hat, price_hat, initial_energy, seed
            )
        result.update(
            load_hat=load_hat.copy(), unbuffered_load_hat=load_hat.copy(),
            pv_hat=pv_hat.copy(), price_hat=price_hat.copy(),
            buffer_kwh=np.zeros(144),
            forecast_metadata={"current_day": issued["metadata"]},
        )
        result["diagnostics"].update(
            history_days=len(view["history_load"]), intraday_revisions=0,
            pv_release_hour=None, residual_samples=0,
            residual_buffer_enabled=False, forecast_policy=forecast_policy,
            price_mode=price_mode if scenario.startswith("Q4") else "S1_fixed",
            price_source=price_meta,
        )
        return result
    # This exact call preserves the reviewed baseline and all Q3 midnight plans.
    if candidate == "baseline" or scenario in UPDATED or len(view["history_load"]) == 0:
        result = midnight_plan(*common, **plan_kwargs)
        result["unbuffered_load_hat"] = result["load_hat"].copy()
        result["buffer_kwh"] = np.zeros(144)
        result["diagnostics"].update(residual_samples=0, residual_buffer_enabled=False)
        return result
    load_hat = view["history_load"].mean(axis=0)
    pv_hat = view["history_pv"].mean(axis=0)
    price_hat = (history_prices.mean(axis=0) if scenario.startswith("Q4")
                 else view["fixed_prices"].copy())
    buffer, samples = residual_buffer(residuals) if candidate == "backup" else (np.zeros(144), 0)
    result = plan_day(load_hat+buffer, pv_hat, price_hat, initial_energy, seed)
    result.update(load_hat=load_hat+buffer, unbuffered_load_hat=load_hat.copy(),
                  pv_hat=pv_hat, price_hat=price_hat, buffer_kwh=buffer)
    result["diagnostics"].update(history_days=len(view["history_load"]),
        intraday_revisions=0, pv_release_hour=None, residual_samples=samples,
        residual_buffer_enabled=candidate == "backup", residual_quantile_alpha=.8,
        residual_quantile_definition="nearest_rank_ceil_alpha_n_clipped_below_at_zero",
        residual_minimum_samples=7, residual_window_days=28)
    return result


def revision(candidate, load_hat, price_hat, new_pv_hat, old_pv_hat,
             previous_g, midnight_targets, initial_energy, seed, *, threshold=0.):
    """Revise only remaining slots; load and planning prices stay frozen all day."""
    arrays = [readonly(v) for v in (load_hat, price_hat, new_pv_hat, old_pv_hat,
                                    previous_g, midnight_targets)]
    load, price, new_pv, old_pv, old_g, targets = arrays
    if candidate == "main":
        result = plan_day(load, new_pv, price, initial_energy, seed, previous_g=old_g)
    elif candidate == "backup":
        if threshold < 0 or not np.isfinite(threshold):
            raise ValueError("Invalid revision threshold")
        difference = old_pv-new_pv  # same frozen load cancels in new minus old net demand
        changed = np.abs(difference) > threshold
        g = old_g.copy()
        g[changed] = np.maximum(0., old_g[changed]+difference[changed])
        # This policy promises an inventory target, not a feasible forecast plan.
        # Any residual is settled by the actual causal controller, never hidden.
        result = {"g": g, "energy": targets.copy(), "c": np.zeros(len(g)),
                  "b": np.zeros(len(g)), "w": np.maximum(g+new_pv-load, 0.),
                  "diagnostics": {"status": "BACKUP_THRESHOLD_REVISION", "degraded": False,
                    "optimization_applicable": False, "forecast_physical_plan": False,
                    "threshold_kwh": threshold, "modified_slots": int(changed.sum()),
                    "inventory_target": "original_midnight_trajectory",
                    "forecast_balance_max_abs_kwh": float(np.max(np.abs(g+new_pv-load-np.maximum(g+new_pv-load, 0.))))}}
    else:
        raise ValueError("Baseline must not receive intraday revisions")
    result.update(load_hat=load.copy(), pv_hat=new_pv.copy(), price_hat=price.copy())
    return result

"""Risk-adjusted 48h Q3 controller with sequential purchase commitments.

Preserve the Q2 planning-row clock and use a separate January warm-up.
No actual outcome array enters the LP; forecasts use explicitly mature slices.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta
from pathlib import Path
import json
import os
import random
import sys
import platform
import numpy as np

from src.microgrid.planner import plan_day
from src.microgrid.q3_ledger import audit_versions
from src.microgrid.data import dump, sha256
from src.microgrid.q4_price import (
    CAUSAL_S4_MEAN7,
    Q3_PRICE_MODES,
    S1_FIXED,
    committed_day_hat,
    freeze_day_price_hat,
    settlement_prices,
    ticks_planning_prices,
)

ORIGIN = datetime(2025, 1, 1)
POLICIES = [(), (6,), (12,), (18,), (6, 12), (6, 18), (12, 18), (6, 12, 18)]
DATES = ["2025-03-20", "2025-06-21", "2025-09-23", "2025-12-21"]
WEIGHTS = np.array([.4, .3, .2, .1])
MAIN_BLOCKS = {6: (35, 71), 12: (71, 107), 18: (107, 143)}
DEFAULT_ALPHA = 0.8


def validate_alpha(alpha):
    value = float(alpha)
    if not 0 < value <= 1:
        raise ValueError("alpha must lie in (0, 1]")
    return value


def stamp(tick):
    return (ORIGIN + timedelta(minutes=10*int(tick))).isoformat()


def policy_name(hours):
    return "none" if not hours else "-".join(map(str, hours))


class Forecasts:
    """Deterministic issued forecast cache; all error maturity is checked by tick."""
    def __init__(self, source, *, stale=False, integration="exact", alpha=DEFAULT_ALPHA,
                 evening_load_correct=False, evening_residual_recalibrate=False):
        self.source = source
        self.stale = stale
        self.integration = integration
        self.alpha = validate_alpha(alpha)
        self.evening_load_correct = bool(evening_load_correct)
        self.evening_residual_recalibrate = bool(evening_residual_recalibrate)
        if self.evening_residual_recalibrate and not self.evening_load_correct:
            raise ValueError("evening residual recalibration requires evening load correction")
        self.cache = {}
        self.corrected_cache = {}
        self.residual_rows = []
        self.evening_decision_records = []

    def point(self, day, hour):
        key = (day, hour)
        if key in self.cache:
            return self.cache[key]
        src = self.source
        issue = day*144 + hour*6
        first = day*144+1 if hour == 0 else issue
        # Up to 48 real hours from issue; stop at the final supplied delivery.
        ticks = np.arange(first, min(issue+288, len(src["load"])*144+1))
        # Complete planning rows end at (j+1)*144+1, never use unfinished row.
        last_complete = day-2 if hour == 0 else day-1
        history = np.arange(max(0, last_complete-27), last_complete+1)
        recent = history[-7:]
        load = np.zeros(len(ticks))
        for target in np.unique((ticks-1)//144):
            mask = (ticks-1)//144 == target
            positions = (ticks[mask]-1) % 144
            chosen = [(i, target-lag) for i, lag in enumerate((7, 14, 21, 28))
                      if target-lag in history]
            if chosen:
                ww = WEIGHTS[[i for i, _ in chosen]]
                curve = np.average(src["load"][[j for _, j in chosen]], axis=0, weights=ww)
            elif len(recent):
                curve = src["load"][recent].mean(axis=0)
            else:
                curve = np.zeros(144)
            load[mask] = curve[positions]

        release_hour = 0 if self.stale else hour
        release = day*144 + release_hour*6
        hourly = src["forecast_hourly_kw"][day, release_hour//6]
        anchor_index = release-2
        anchor = (float(hourly[0]) if anchor_index < 0 else
                  float(src["pv"].reshape(-1)[anchor_index]*6))
        # A stale forecast retains its midnight anchor AND midnight extension.
        pv_last_complete = day-2 if release_hour == 0 else day-1
        pv_history = np.arange(max(0, pv_last_complete-6), pv_last_complete+1)
        hist_curve = (src["pv"][pv_history].mean(axis=0)*6 if len(pv_history)
                      else np.zeros(144))
        node_ticks = np.r_[release+np.arange(25)*6,
                           np.arange(release+150, max(release+151, int(ticks[-1])+2))]
        node_power = np.r_[anchor, hourly,
                           hist_curve[(node_ticks[25:]-1) % 144]]
        left = np.interp(ticks, node_ticks, node_power)
        right = np.interp(ticks+1, node_ticks, node_power)
        pv = (left+right)/12 if self.integration == "exact" else left/6
        metadata = {
            "issued_at": stamp(issue), "input_cutoff": stamp(issue),
            "forecast_issued_at": stamp(release), "anchor_actual_start":
            None if anchor_index < 0 else stamp(anchor_index+1),
            "latest_complete_load_row": None if last_complete < 0 else str(src["dates"][last_complete]),
            "pv_extension_history_rows": [str(src["dates"][j]) for j in pv_history],
            "load_history_rows_available": [str(src["dates"][j]) for j in history],
            "horizon_slots": len(ticks), "integration": self.integration,
        }
        result = {"ticks": ticks, "load": load, "pv": pv, "metadata": metadata}
        self.cache[key] = result
        return result

    def corrected_point(self, day, hour):
        """L18 load-corrected point forecast; isolated from the uncorrected cache."""
        if hour != 18 or not self.evening_load_correct:
            return self.point(day, hour)
        key = (day, hour)
        if key in self.corrected_cache:
            return self.corrected_cache[key]
        base = self.point(day, hour)
        payload = {
            "ticks": base["ticks"],
            "load": np.array(base["load"], copy=True),
            "pv": np.array(base["pv"], copy=True),
            "metadata": dict(base["metadata"]),
        }
        payload = self.apply_evening_load_correction(day, payload)
        self.corrected_cache[key] = payload
        return payload

    def _calibrate_margin(self, day, hour, ticks, issue, past_getter, *, archive=False):
        bins = (ticks - issue) // 6
        margin = np.zeros(len(ticks))
        counts = {}
        latest_error_end = None
        if day >= 5:
            pools = {}
            for past_day in range(max(0, day - 14), day):
                past = past_getter(past_day, hour)
                pt = past["ticks"]
                mature = pt + 1 <= issue
                selected = pt[mature]
                lhat = past["load"][mature]
                vhat = past["pv"][mature]
                l_act = self.source["load"].reshape(-1)[selected - 1]
                v_act = self.source["pv"].reshape(-1)[selected - 1]
                errors = (l_act - v_act) - (lhat - vhat)
                bb = ((pt - (past_day * 144 + hour * 6)) // 6)[mature]
                for b in np.unique(bb):
                    pools.setdefault(int(b), []).extend(errors[bb == b].tolist())
                if len(selected):
                    latest_error_end = max(latest_error_end or 0, int(selected[-1] + 1))
                if archive and hour == 18 and len(selected):
                    past_rows = (selected - 1) // 144
                    past_slots = (selected - 1) % 144
                    bias = float(past["metadata"].get("evening_bias_kwh", 0.0))
                    in_corr = (past_rows == past_day) & (past_slots >= 107)
                    for idx in range(len(selected)):
                        self.residual_rows.append((
                            day, past_day, int(selected[idx]), int(bb[idx]),
                            float(lhat[idx]), float(vhat[idx]),
                            float(l_act[idx]), float(v_act[idx]), float(errors[idx]),
                            bias, bool(in_corr[idx]), int(selected[idx] + 1),
                        ))
            for b in np.unique(bins):
                samples = pools.get(int(b), [])
                counts[str(int(b))] = len(samples)
                if samples:
                    margin[bins == b] = max(
                        0.,
                        float(np.quantile(samples, self.alpha, method="linear")),
                    )
        return margin, counts, latest_error_end

    def decision(self, day, hour):
        result = self.point(day, hour)
        ticks = result["ticks"]
        issue = day*144+hour*6
        use_corrected = self.evening_residual_recalibrate and hour == 18
        past_getter = self.corrected_point if use_corrected else self.point
        margin, counts, latest_error_end = self._calibrate_margin(
            day, hour, ticks, issue, past_getter, archive=use_corrected,
        )
        payload = dict(result, load=np.array(result["load"], copy=True),
                       pv=np.array(result["pv"], copy=True), margin=margin,
                       metadata=dict(result["metadata"]),
                       risk_metadata={"alpha": float(self.alpha), "max_prior_releases": 14,
                                      "quantile_method": "linear", "clip_negative": True,
                                      "sample_counts": counts,
                                      "residual_source": (
                                          "corrected_evening_load" if use_corrected
                                          else "uncorrected_point"
                                      ),
                                      "latest_error_end": None if latest_error_end is None else stamp(latest_error_end)})
        if self.evening_load_correct and hour == 18:
            payload = self.apply_evening_load_correction(day, payload)
            if use_corrected:
                payload["metadata"] = dict(
                    payload["metadata"],
                    evening_residual_recalibrate=True,
                )
                self.evening_decision_records.append({
                    "day": int(day),
                    "issued_at": stamp(issue),
                    "input_cutoff": stamp(issue),
                    "evening_bias_kwh": float(payload["metadata"]["evening_bias_kwh"]),
                    "evening_slots_corrected": int(payload["metadata"]["evening_slots_corrected"]),
                    "margin_mean_kwh": float(np.mean(payload["margin"])),
                    "margin_max_kwh": float(np.max(payload["margin"]) if len(payload["margin"]) else 0.0),
                    "same_row_evening_margin_mean_kwh": float(np.mean(
                        payload["margin"][((payload["ticks"] - 1) // 144 == day)
                                          & ((payload["ticks"] - 1) % 144 >= 107)]
                    )) if np.any(((payload["ticks"] - 1) // 144 == day)
                                 & ((payload["ticks"] - 1) % 144 >= 107)) else 0.0,
                    "latest_error_end": payload["risk_metadata"]["latest_error_end"],
                    "sample_counts": counts,
                })
        return payload

    def weekday_day_curve(self, day):
        last_complete = day - 1
        history = np.arange(max(0, last_complete - 27), last_complete + 1)
        recent = history[-7:]
        chosen = [(i, day - lag) for i, lag in enumerate((7, 14, 21, 28)) if day - lag in history]
        if chosen:
            ww = WEIGHTS[[i for i, _ in chosen]]
            return np.average(self.source["load"][[j for _, j in chosen]], axis=0, weights=ww)
        if len(recent):
            return self.source["load"][recent].mean(axis=0)
        return np.zeros(144)

    def apply_evening_load_correction(self, day, payload):
        """Shift remaining same-row evening load by today's 12:00–18:00 observed bias.

        Afternoon slots [71, 107) have all ended by the 18:00 decision. The bias
        is not applied to later planning rows, and it does not re-estimate PV.
        """
        curve = np.asarray(self.weekday_day_curve(day), dtype=float)
        actual = np.asarray(self.source["load"][day, 71:107], dtype=float)
        hat = curve[71:107]
        bias = float(np.mean(actual - hat))
        ticks = payload["ticks"]
        slots = (ticks - 1) % 144
        rows = (ticks - 1) // 144
        mask = (rows == day) & (slots >= 107)
        payload["load"][mask] += bias
        payload["metadata"] = dict(
            payload["metadata"],
            evening_load_correct=True,
            evening_bias_window="12:00-18:00",
            evening_bias_kwh=bias,
            evening_slots_corrected=int(mask.sum()),
            evening_weekday_afternoon_mean_kwh=float(hat.mean()),
            evening_observed_afternoon_mean_kwh=float(actual.mean()),
        )
        return payload


def dispatch(q, load, pv, soc):
    x = q + pv-load
    c = min(max(x, 0), 5000/6, max(0, (10800-soc)/.9))
    d = min(max(-x, 0), 5000/6, max(0, .9*(soc-1200)))
    e, w = max(-x-d, 0), max(x-c, 0)
    return c, d, e, w, soc+.9*c-d/.9


def six_hour_mask(hour, remaining):
    start, end = MAIN_BLOCKS[hour]
    if remaining < end-start:
        raise ValueError("remaining contract is shorter than the six-hour block")
    editable = np.zeros(remaining, dtype=bool)
    editable[:end-start] = True
    return editable, end


def run_policy(source, hours, seed, destination, *, stale=False, integration="exact",
               single_block=False, revision="remaining", days=365,
               price_mode=S1_FIXED, alpha=DEFAULT_ALPHA, forecasts=None,
               evening_load_correct=False, evening_residual_recalibrate=False):
    if revision not in ("remaining", "six_hour"):
        raise ValueError("revision must be remaining or six_hour")
    if revision == "six_hour" and single_block:
        raise ValueError("six_hour revision cannot reuse the truncated single_block control")
    if price_mode not in Q3_PRICE_MODES:
        raise ValueError(f"unsupported price_mode: {price_mode}")
    if price_mode != S1_FIXED and "prices" not in source:
        raise ValueError("Q4 sequential settlement requires Attachment-4 prices")
    alpha = validate_alpha(alpha)
    destination.mkdir(parents=True, exist_ok=False)
    if forecasts is None:
        forecasts = Forecasts(
            source, stale=stale, integration=integration, alpha=alpha,
            evening_load_correct=evening_load_correct,
            evening_residual_recalibrate=evening_residual_recalibrate,
        )
    else:
        if forecasts.stale != stale or forecasts.integration != integration:
            raise ValueError("shared Forecasts stale/integration must match run_policy")
        if forecasts.evening_load_correct != evening_load_correct:
            raise ValueError("shared Forecasts evening_load_correct must match run_policy")
        if forecasts.evening_residual_recalibrate != evening_residual_recalibrate:
            raise ValueError("shared Forecasts evening_residual_recalibrate must match run_policy")
        forecasts.alpha = alpha
    fields = "q0 qfinal charge discharge emergency waste soc_start soc_end load pv price refund penalty up_cost".split()
    a = {key: np.zeros((days, 144)) for key in fields}
    if price_mode != S1_FIXED:
        a["price_hat"] = np.zeros((days, 144))
    daily, diagnostics = [], []
    soc, midnight_soc = 6000., 6000.
    total_events = 0
    with (destination/"versions.jsonl").open("w", encoding="utf-8") as ledger_file, \
         (destination/"plans.jsonl").open("w", encoding="utf-8") as plan_file:
        for day in range(days):
            active = np.zeros(144)
            versions = []
            frozen_hat, price_meta = freeze_day_price_hat(source, day, price_mode=price_mode)
            settle_p = settlement_prices(source, day, price_mode=price_mode)
            for slot in range(144):
                hour = {0: 0, 35: 6, 71: 12, 107: 18}.get(slot)
                if hour == 0 or hour in hours:
                    forecast = forecasts.decision(day, hour)
                    ticks = forecast["ticks"]
                    price = ticks_planning_prices(
                        source, day, ticks, price_mode=price_mode, frozen_hat=frozen_hat,
                    )
                    net = forecast["load"]-forecast["pv"]+forecast["margin"]
                    old = None if hour == 0 else active[slot:].copy()
                    initial = midnight_soc if hour == 0 else soc
                    if hour and revision == "six_hour":
                        editable, block_end = six_hour_mask(hour, len(old))
                        plan = plan_day(np.maximum(net, 0), np.maximum(-net, 0), price,
                                        initial, seed, previous_g=old,
                                        editable_mask=editable, forecast_emergency=True)
                    else:
                        plan = plan_day(np.maximum(net, 0), np.maximum(-net, 0), price,
                                        initial, seed, previous_g=old)
                    diag = plan["diagnostics"]
                    if diag["degraded"] or not diag["final_physical"]["passed"]:
                        dump(destination/"failed_plan.json", diag)
                        raise RuntimeError(f"Uncertified plan day={day} hour={hour}")
                    if hour == 0:
                        active[:] = plan["g"][:144]
                    elif revision == "six_hour":
                        active[slot:block_end] = plan["g"][:block_end-slot]
                        frozen_plan = plan["g"][block_end-slot:len(old)]
                        if np.max(np.abs(frozen_plan-old[block_end-slot:]), initial=0) > 1e-5:
                            dump(destination/"failed_plan.json", diag)
                            raise RuntimeError(f"Frozen purchase changed day={day} hour={hour}")
                    else:
                        end = ({6: 71, 12: 107, 18: 144}[hour] if single_block else 144)
                        active[slot:end] = plan["g"][:end-slot]
                    if hour == 0:
                        a["q0"][day] = active
                    version = dict(forecast["metadata"], date=str(source["dates"][day]),
                                   version_id=f"{day}:{hour}",
                                   previous_version_id=versions[-1]["version_id"] if versions else None,
                                   q=active.tolist(), actual_soc_at_issue=initial,
                                   risk_metadata=forecast["risk_metadata"],
                                   revision=revision,
                                   price_mode=price_mode,
                                   price_source=price_meta,
                                   submit_end_slot=None if hour == 0 else (
                                       MAIN_BLOCKS[hour][1] if revision == "six_hour" else
                                       ({6: 71, 12: 107, 18: 144}[hour] if single_block else 144)))
                    versions.append(version)
                    ledger_file.write(json.dumps(version, ensure_ascii=False)+"\n")
                    full_plan = dict(version, ticks=ticks.tolist(), load_hat=forecast["load"].tolist(),
                                     pv_hat=forecast["pv"].tolist(), margin=forecast["margin"].tolist(),
                                     planned_q=plan["g"].tolist(), planned_c=plan["c"].tolist(),
                                     planned_d=plan["b"].tolist(), planned_w=plan["w"].tolist(),
                                     planned_e_hat=plan.get("e_hat", np.zeros(len(plan["g"]))).tolist(),
                                     planned_soc=plan["energy"].tolist(), diagnostics=diag)
                    plan_file.write(json.dumps(full_plan, ensure_ascii=False)+"\n")
                    diagnostics.append({"day": day, "hour": hour,
                                        "balance": diag["final_physical"]["balance_max_abs_kwh"],
                                        "soc": diag["final_physical"]["state_max_abs_kwh"],
                                        "recovery_cost_change": diag["recovery"]["cost_after"]-diag["recovery"]["cost_before"],
                                        "primary_cost_increase": diag["primary_cost_increase"],
                                        "forecast_emergency_kwh": diag["recovery"].get("forecast_emergency_kwh", 0.0)})
                    total_events += 1
                # The last row slot starts at next midnight. Remember its PRE-slot
                # SOC for next original plan; its truth never enters that plan.
                if slot == 143:
                    midnight_soc = soc
                q = active[slot]
                load, pv = source["load"][day, slot], source["pv"][day, slot]
                c, d, e, w, after = dispatch(q, load, pv, soc)
                for key, value in dict(qfinal=q, charge=c, discharge=d, emergency=e, waste=w,
                                       soc_start=soc, soc_end=after, load=load, pv=pv,
                                       price=settle_p[slot]).items():
                    a[key][day, slot] = value
                if price_mode != S1_FIXED:
                    stored_hat = committed_day_hat(frozen_hat)
                    a["price_hat"][day, slot] = (
                        settle_p[slot] if stored_hat is None else stored_hat[slot]
                    )
                soc = after
            report = audit_versions(settle_p,
                                    [stamp(day*144+s+1) for s in range(144)],
                                    versions, a["emergency"][day])
            for event in report["events"]:
                a["refund"][day] -= settle_p*event["delta_down_kwh"]
                a["penalty"][day] += .5*settle_p*event["delta_down_kwh"]
                a["up_cost"][day] += 1.5*settle_p*event["delta_up_kwh"]
            report.pop("events")
            report.pop("final_q")
            report.update(date=str(source["dates"][day]), soc_start_kwh=float(a["soc_start"][day, 0]),
                          soc_end_kwh=float(soc))
            daily.append(report)
            if day % 30 == 0:
                print(destination.name, "day", day+1, flush=True)
    np.savez_compressed(destination/"slots.npz", **a)
    dump(destination/"daily.json", daily)
    dump(destination/"planner_checks.json", diagnostics)
    if forecasts.evening_residual_recalibrate:
        dump(destination/"evening_decision_records.json", forecasts.evening_decision_records)
        if forecasts.residual_rows:
            np.savez_compressed(
                destination/"evening_residual_samples.npz",
                decision_day=np.array([r[0] for r in forecasts.residual_rows], dtype=np.int32),
                source_day=np.array([r[1] for r in forecasts.residual_rows], dtype=np.int32),
                target_tick=np.array([r[2] for r in forecasts.residual_rows], dtype=np.int32),
                lead_bin=np.array([r[3] for r in forecasts.residual_rows], dtype=np.int32),
                lhat_corr=np.array([r[4] for r in forecasts.residual_rows], dtype=np.float64),
                vhat=np.array([r[5] for r in forecasts.residual_rows], dtype=np.float64),
                l_act=np.array([r[6] for r in forecasts.residual_rows], dtype=np.float64),
                v_act=np.array([r[7] for r in forecasts.residual_rows], dtype=np.float64),
                residual=np.array([r[8] for r in forecasts.residual_rows], dtype=np.float64),
                bias_s=np.array([r[9] for r in forecasts.residual_rows], dtype=np.float64),
                in_correction_range=np.array([r[10] for r in forecasts.residual_rows], dtype=bool),
                target_end_tick=np.array([r[11] for r in forecasts.residual_rows], dtype=np.int32),
            )
        else:
            np.savez_compressed(
                destination/"evening_residual_samples.npz",
                decision_day=np.zeros(0, dtype=np.int32),
                source_day=np.zeros(0, dtype=np.int32),
                target_tick=np.zeros(0, dtype=np.int32),
                lead_bin=np.zeros(0, dtype=np.int32),
                lhat_corr=np.zeros(0, dtype=np.float64),
                vhat=np.zeros(0, dtype=np.float64),
                l_act=np.zeros(0, dtype=np.float64),
                v_act=np.zeros(0, dtype=np.float64),
                residual=np.zeros(0, dtype=np.float64),
                bias_s=np.zeros(0, dtype=np.float64),
                in_correction_range=np.zeros(0, dtype=bool),
                target_end_tick=np.zeros(0, dtype=np.int32),
            )
    metrics = {"hours": list(hours), "stale": stale, "integration": integration,
               "single_block": single_block, "revision": revision,
               "price_mode": price_mode, "alpha": float(alpha),
               "evening_load_correct": bool(forecasts.evening_load_correct),
               "evening_residual_recalibrate": bool(forecasts.evening_residual_recalibrate),
               "alpha_definition": "nonnegative_empirical_net_load_quantile_by_release_and_lead",
               "planning_events": total_events,
               "january_validation": aggregate(daily[14:31]),
               "evaluation": aggregate(daily[31:]), "full_year": aggregate(daily)}
    dump(destination/"metrics.json", metrics)
    return metrics


def aggregate(rows):
    if not rows:
        return {}
    keys = [key for key, value in rows[0].items() if isinstance(value, (int, float))
            and key not in ("passed", "soc_start_kwh", "soc_end_kwh", "max_adjustments_per_slot")]
    return {**{key: sum(row[key] for row in rows) for key in keys},
            "soc_start_kwh": rows[0]["soc_start_kwh"], "soc_end_kwh": rows[-1]["soc_end_kwh"],
            "days": len(rows), "max_adjustments_per_slot": max(row["max_adjustments_per_slot"] for row in rows)}


def parse_hours(value):
    if value is None or str(value).strip().lower() in {"", "none"}:
        return None
    hours = tuple(int(part.strip()) for part in str(value).split(",") if part.strip())
    if any(hour not in (6, 12, 18) for hour in hours) or len(set(hours)) != len(hours):
        raise ValueError("hours must be a unique subset of 6,12,18")
    return tuple(sorted(hours))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--days", type=int, default=365)
    parser.add_argument("--mode", choices=("baseline", "main"), default="baseline")
    parser.add_argument("--evening-load-correct", action="store_true",
                        help="Q3-M6H-L18 control: 18:00 uses today's observed afternoon load bias")
    parser.add_argument("--evening-residual-recalibrate", action="store_true",
                        help="Q3-M6H-L18-RCAL: recalibrate 18:00 risk from corrected residuals")
    parser.add_argument("--hours", default="",
                        help="Freeze update hours; required with --evening-load-correct")
    args = parser.parse_args()
    seed = int(os.environ["CUMCM_RANDOM_SEED"])
    random.seed(seed)
    np.random.seed(seed)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    revision = "six_hour" if args.mode == "main" else "remaining"
    frozen_hours = parse_hours(args.hours)
    with np.load(args.inputs, allow_pickle=False) as raw:
        source = {key: raw[key].copy() for key in ("load", "pv", "dates", "fixed_prices", "forecast_hourly_kw")}
    if args.evening_residual_recalibrate and not args.evening_load_correct:
        raise ValueError("evening residual recalibration requires --evening-load-correct")
    if args.evening_load_correct:
        if args.mode != "main":
            raise ValueError("evening load correction is defined only on Q3-M6H")
        if frozen_hours != (6, 12, 18):
            raise ValueError("Q3-M6H-L18 freezes hours 6,12,18 and does not re-select U")
        hours = frozen_hours
        rcal = bool(args.evening_residual_recalibrate)
        freeze = {
            "hours": list(hours),
            "selection_period": "inherited_from_Q3-M6H",
            "criterion": (
                "fixed three updates; 18:00 corrected load plus matching residual recalibration; no U re-selection"
                if rcal else
                "fixed three updates; 18:00 uses observed afternoon load bias; no U re-selection"
            ),
            "test_used_for_selection": False,
            "mode": "main_l18_rcal" if rcal else "main_l18",
            "revision": revision,
            "evening_load_correct": True,
            "evening_residual_recalibrate": rcal,
            "post_hoc_diagnostic": rcal,
        }
        dump(args.output_dir/"selected_policy.json", freeze)
        chosen = run_policy(
            source, hours, seed, args.output_dir/policy_name(hours),
            revision=revision, days=args.days, evening_load_correct=True,
            evening_residual_recalibrate=rcal,
        )
        summary = {
            "mode": "main_l18_rcal" if rcal else "main_l18",
            "revision": revision,
            "model_id": "Q3-M6H-L18-RCAL" if rcal else "Q3-M6H-L18",
            "role": "control_not_main",
            "policies": [chosen],
            "selected": chosen,
            "frozen_selection": freeze,
            "human_review_status": "pending",
            "status": "COMPUTED_PENDING_INDEPENDENT_VERIFICATION",
        }
    elif frozen_hours is not None:
        # Replay the submitted policy without repeating the exploratory search.
        freeze = {"hours": list(frozen_hours), "selection_period": "fixed", "mode": args.mode}
        dump(args.output_dir/"selected_policy.json", freeze)
        chosen = run_policy(source, frozen_hours, seed, args.output_dir/policy_name(frozen_hours),
                            revision=revision, days=args.days)
        summary = {"mode": args.mode, "revision": revision, "selected": chosen,
                   "frozen_selection": freeze, "policies": [chosen]}
    else:
        validations = []
        for hours in POLICIES:
            validations.append(run_policy(source, hours, seed,
                                          args.output_dir/("validation_"+policy_name(hours)),
                                          revision=revision, days=31))
        validation_winner = min(validations, key=lambda r: r["january_validation"]["total_cost_yuan"])
        hours = tuple(validation_winner["hours"])
        freeze = {"hours": list(hours), "selection_period": "2025-01-15/2025-01-31",
                  "criterion": "minimum validation total cost; predefined policy order breaks exact ties",
                  "test_used_for_selection": False, "mode": args.mode, "revision": revision}
        # Written BEFORE any February execution. Full runs deterministically replay
        # January, and check it against these separately frozen validation results.
        dump(args.output_dir/"selected_policy.json", freeze)
        results = []
        for hours in POLICIES:
            results.append(run_policy(source, hours, seed, args.output_dir/policy_name(hours),
                                      revision=revision, days=args.days))
        for validation, full in zip(validations, results):
            if validation["january_validation"] != full["january_validation"]:
                raise RuntimeError("January replay differs from frozen validation")
        chosen = next(r for r in results if r["hours"] == freeze["hours"])
        hours = tuple(chosen["hours"])
        summary = {"mode": args.mode, "revision": revision, "model_id": "Q3-M6H" if args.mode == "main" else "Q3-BSEQ",
                   "policies": results, "selected": chosen, "frozen_selection": freeze,
                   "ex_post_full_year_best": min(results, key=lambda r: r["full_year"]["total_cost_yuan"])["hours"],
                   "ex_post_evaluation_best": min(results, key=lambda r: r["evaluation"].get("total_cost_yuan", 0))["hours"],
                   "human_review_status": "pending", "status": "COMPUTED_PENDING_INDEPENDENT_VERIFICATION"}
        if args.mode == "baseline":
            control = run_policy(source, hours, seed, args.output_dir/"stale", stale=True, days=args.days)
            startpoint = run_policy(source, hours, seed, args.output_dir/"startpoint", integration="start", days=args.days)
            previous = run_policy(source, hours, seed, args.output_dir/"single_block", single_block=True, days=args.days)
            summary.update(stale_control=control, startpoint_control=startpoint,
                           single_block_control=previous)
    dump(args.output_dir/"q3_results.json", summary)
    dump(args.output_dir/"metrics.json", chosen)
    import scipy
    dump(args.output_dir/"environment.json", {"python": sys.version, "platform": platform.platform(),
          "numpy": np.__version__, "scipy": scipy.__version__, "seed": seed,
          "input_sha256": sha256(args.inputs), "command": sys.argv,
          "code_sha256": {str(path): sha256(path) for path in
                           (Path(__file__), Path("src/microgrid/planner.py"), Path("src/microgrid/q3_ledger.py"))}})


if __name__ == "__main__":
    main()

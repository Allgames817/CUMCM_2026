"""Shared energy balance checks and evaluation metrics."""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

FLOW_KEYS = ("g", "u", "c", "b", "w")


def csv_write(path, rows, headers=None):
    with Path(path).open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def summarize(arr, start=0):
    g, u, c, b, w = [arr[key][start:] for key in FLOW_KEYS]
    load, pv, prices = [arr[key][start:] for key in ("load", "pv", "price")]
    energy = arr["energy"][start:]
    balance = g + u + pv + b - load - c - w
    state = energy[:, 1:] - energy[:, :-1] - .9*c + b/.9
    violations = {
        "balance": float(np.max(np.abs(balance))),
        "state": float(np.max(np.abs(state))),
        "negative_flow": max(0., -float(min(x.min() for x in (g,u,c,b,w)))),
        "energy_bounds": max(0., float(1200-energy.min()), float(energy.max()-10800)),
        "power": max(0., float(max(c.max(), b.max())-5000/6)),
        "simultaneous_charge_discharge": float(np.max(np.minimum(c,b))),
        "emergency_charging": float(np.max(np.minimum(u,c))),
        "emergency_with_surplus": float(np.max(np.minimum(u,w))),
        "cross_day_continuity": float(np.max(np.abs(energy[1:,0]-energy[:-1,-1]))) if len(energy)>1 else 0.,
    }
    ordinary = float(np.sum(prices*g))
    emergency = float(np.sum(5*prices*u))
    # Independent net-flow identity for energy conservation across the full interval.
    loss = float(np.sum(.1*c+(1/.9-1)*b))
    conservation = float(g.sum()+u.sum()+pv.sum()-load.sum()-w.sum()-loss-(energy[-1,-1]-energy[0,0]))
    return {"days": len(g), "slots": int(g.size), "ordinary_cost_yuan": ordinary,
            "emergency_cost_yuan": emergency, "adjustment_cost_yuan": 0.,
            "total_cost_yuan": ordinary+emergency,
            "ordinary_kwh": float(g.sum()), "emergency_kwh": float(u.sum()),
            "total_purchase_kwh": float(g.sum()+u.sum()), "surplus_kwh": float(w.sum()),
            "charge_kwh": float(c.sum()), "discharge_kwh": float(b.sum()),
            "storage_loss_kwh": loss, "energy_start_kwh": float(energy[0,0]),
            "energy_end_kwh": float(energy[-1,-1]),
            "minimum_energy_kwh": float(energy.min()), "maximum_energy_kwh": float(energy.max()),
            "max_emergency_power_kw": float(u.max()*6),
            "whole_interval_conservation_error_kwh": abs(conservation),
            "max_residuals_kwh": violations,
            "physical_pass": bool(max(violations.values()) <= 1e-5 and abs(conservation)<=1e-5),
            "nonfinite_values": sum(int((~np.isfinite(x)).sum()) for x in (g,u,c,b,w,load,pv,prices,energy)),
            "subthreshold_emergency_kwh": float(u[(u>0)&(u<=1e-5)].sum())}


def error_metrics(actual, predicted):
    diff = np.asarray(actual)-np.asarray(predicted)
    return {"MAE": float(np.abs(diff).mean()), "RMSE": float(np.sqrt(np.mean(diff**2))),
            "bias_actual_minus_forecast": float(diff.mean()), "n": int(diff.size)}

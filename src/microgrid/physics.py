"""Causal, ten-minute execution for the approved microgrid baseline policies.

Flows are in kWh per interval; the storage state is in kWh.
All energy quantities are kWh at the microgrid bus except ``energy`` and
``target_energy``, which are internal battery energy.  Prices are settlement
prices in yuan/kWh, used only for ex-post billing, never for feedback actions.
No prediction or optimization is performed here.  A call covers one day's
already committed policy (shorter horizons are also accepted for toy checks).
"""

from __future__ import annotations

from typing import Any, Sequence

import numpy as np


DELTA_T_HOURS = 1.0 / 6.0
ENERGY_MIN_KWH = 1200.0
ENERGY_MAX_KWH = 10800.0
INITIAL_ENERGY_KWH = 6000.0
POWER_LIMIT_KW = 5000.0
SLOT_ENERGY_LIMIT_KWH = POWER_LIMIT_KW * DELTA_T_HOURS
ETA_CHARGE = 0.9
ETA_DISCHARGE = 0.9
EMERGENCY_PRICE_MULTIPLIER = 5.0
ENERGY_TOLERANCE_KWH = 1.0e-5
FEEDBACK_TARGET_INVENTORY = "target_inventory"
FEEDBACK_CPLUS = "cplus"
FEEDBACK_DRELAX = "drelax"
FEEDBACK_RULES = (FEEDBACK_TARGET_INVENTORY, FEEDBACK_CPLUS, FEEDBACK_DRELAX)
DRELAX_DELTA_KWH = 0.05 * (ENERGY_MAX_KWH - ENERGY_MIN_KWH)


def _vector(values: Sequence[float], name: str, *, length: int | None = None) -> np.ndarray:
    """Return an owned finite one-dimensional float vector, without cleaning it."""
    try:
        result = np.array(values, dtype=float, copy=True)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a finite one-dimensional numeric array") from exc
    if result.ndim != 1 or result.size == 0:
        raise ValueError(f"{name} must be a nonempty one-dimensional array")
    if length is not None and result.size != length:
        raise ValueError(f"{name} must have length {length}, got {result.size}")
    if not np.all(np.isfinite(result)):
        raise ValueError(f"{name} must contain only finite values")
    return result


def _nonnegative(values: np.ndarray, name: str) -> None:
    if np.any(values < 0.0):
        raise ValueError(f"{name} must be nonnegative; inputs are not silently clipped")


def _state_range(values: np.ndarray, name: str) -> None:
    # Tolerated solver roundoff remains in the returned values and diagnostics.
    # It is not silently reset or projected onto a new state trajectory.
    if np.any(values < ENERGY_MIN_KWH - ENERGY_TOLERANCE_KWH) or np.any(
        values > ENERGY_MAX_KWH + ENERGY_TOLERANCE_KWH
    ):
        raise ValueError(f"{name} must lie within the approved 1200--10800 kWh range")


def emergency_events(u: Sequence[float]) -> dict[str, Any]:
    """Merge consecutive slots with u > 1e-5 within the supplied day only.

    Slot boundaries are zero-based and the right boundary is exclusive.  All
    positive energy at or below the threshold is retained in the reconciliation
    fields, even when it splits two reported events.  Call once per calendar day
    so events can never cross midnight.  No date or time zone is inferred here.
    """
    emergency = _vector(u, "u")
    _nonnegative(emergency, "u")
    mask = emergency > ENERGY_TOLERANCE_KWH
    events: list[dict[str, int | float]] = []
    start: int | None = None
    for slot in range(emergency.size + 1):
        active = slot < emergency.size and bool(mask[slot])
        if active and start is None:
            start = slot
        elif not active and start is not None:
            events.append(
                {
                    "slot_start": start,
                    "slot_end_exclusive": slot,
                    "energy": float(np.sum(emergency[start:slot])),
                }
            )
            start = None
    total = float(np.sum(emergency))
    reported = float(sum(event["energy"] for event in events))
    subthreshold = float(np.sum(emergency[~mask]))
    return {
        "events": events,
        "threshold_kwh": ENERGY_TOLERANCE_KWH,
        "total_energy_kwh": total,
        "reported_event_energy_kwh": reported,
        "subthreshold_energy_kwh": subthreshold,
        "subthreshold_positive_slot_count": int(np.count_nonzero((emergency > 0.0) & ~mask)),
        "reconciliation_residual_kwh": abs(total - reported - subthreshold),
    }


def _max_positive(values: np.ndarray) -> float:
    return float(max(0.0, float(np.max(values))))


def _dispatch_metrics(
    load: np.ndarray,
    pv: np.ndarray,
    prices: np.ndarray,
    g: np.ndarray,
    c: np.ndarray,
    b: np.ndarray,
    w: np.ndarray,
    u: np.ndarray,
    energy: np.ndarray,
    targets: np.ndarray,
    *,
    storage_enabled: bool,
) -> dict[str, Any]:
    """Recompute physical identities and bill from the returned trajectories."""
    balance = g + u + pv + b - load - c - w
    state_balance = np.diff(energy) - ETA_CHARGE * c + b / ETA_DISCHARGE
    residuals = {
        "bus_balance_max_abs_kwh": float(np.max(np.abs(balance))),
        "state_recursion_max_abs_kwh": float(np.max(np.abs(state_balance))),
        "energy_below_min_max_kwh": _max_positive(ENERGY_MIN_KWH - energy),
        "energy_above_max_max_kwh": _max_positive(energy - ENERGY_MAX_KWH),
        "charge_above_limit_max_kwh": _max_positive(c - SLOT_ENERGY_LIMIT_KWH),
        "discharge_above_limit_max_kwh": _max_positive(b - SLOT_ENERGY_LIMIT_KWH),
        "triangle_above_limit_max_kwh": _max_positive(c + b - SLOT_ENERGY_LIMIT_KWH),
        "negative_flow_max_kwh": _max_positive(-np.concatenate((g, c, b, w, u))),
        "simultaneous_charge_discharge_max_kwh": float(np.max(np.minimum(c, b))),
        "emergency_charging_overlap_max_kwh": float(np.max(np.minimum(c, u))),
        "unserved_balance_max_kwh": _max_positive(-balance),
        "emergency_deficit_identity_max_abs_kwh": float(
            np.max(np.abs(u - np.maximum(load - g - pv - b, 0.0)))
        ),
        "horizon_state_balance_abs_kwh": abs(
            float(energy[-1] - energy[0])
            - ETA_CHARGE * float(np.sum(c))
            + float(np.sum(b)) / ETA_DISCHARGE
        ),
        "horizon_bus_balance_abs_kwh": abs(float(np.sum(balance))),
    }
    if not storage_enabled:
        residuals.update(
            {
                "disabled_storage_state_change_max_kwh": float(np.max(np.abs(energy - energy[0]))),
                "disabled_storage_flow_max_kwh": float(np.max(c + b)),
            }
        )
    violations = {key: value for key, value in residuals.items() if value > ENERGY_TOLERANCE_KWH}
    ordinary_cost = float(np.dot(prices, g))
    emergency_cost = EMERGENCY_PRICE_MULTIPLIER * float(np.dot(prices, u))
    total_cost = ordinary_cost + emergency_cost
    event_info = emergency_events(u)
    result: dict[str, Any] = {
        "slot_count": int(load.size),
        "storage_enabled": bool(storage_enabled),
        "ordinary_cost": ordinary_cost,
        "emergency_cost": emergency_cost,
        "actualcost": total_cost,
        "total_cost": total_cost,
        "ordinary_energy_kwh": float(np.sum(g)),
        "emergency_energy_kwh": float(np.sum(u)),
        "purchased_energy_kwh": float(np.sum(g) + np.sum(u)),
        "charged_energy_kwh": float(np.sum(c)),
        "discharged_energy_kwh": float(np.sum(b)),
        "surplus_energy_kwh": float(np.sum(w)),
        "load_energy_kwh": float(np.sum(load)),
        "pv_energy_kwh": float(np.sum(pv)),
        "initial_energy_kwh": float(energy[0]),
        "final_energy_kwh": float(energy[-1]),
        "energy_change_kwh": float(energy[-1] - energy[0]),
        "conversion_loss_kwh": float(
            (1.0 - ETA_CHARGE) * np.sum(c) + (1.0 / ETA_DISCHARGE - 1.0) * np.sum(b)
        ),
        "storage_throughput_kwh": float(np.sum(c + b)),
        "max_charge_power_kw": float(np.max(c) / DELTA_T_HOURS),
        "max_discharge_power_kw": float(np.max(b) / DELTA_T_HOURS),
        "max_emergency_power_kw": float(np.max(u) / DELTA_T_HOURS),
        "max_target_tracking_error_kwh": float(np.max(np.abs(energy - targets))),
        "terminal_target_error_kwh": float(energy[-1] - targets[-1]),
        "emergency_positive_slot_count": int(np.count_nonzero(u > 0.0)),
        "emergency_reported_slot_count": int(np.count_nonzero(u > ENERGY_TOLERANCE_KWH)),
        "emergency_event_count": len(event_info["events"]),
        "subthreshold_emergency_energy_kwh": event_info["subthreshold_energy_kwh"],
        "event_energy_reconciliation_residual_kwh": event_info["reconciliation_residual_kwh"],
        "energy_tolerance_kwh": ENERGY_TOLERANCE_KWH,
        "constraint_residuals": residuals,
        "constraint_violations": violations,
        "constraints_passed": not violations,
    }
    # Finite numeric inputs must not silently yield unusable JSON metrics after
    # overflow.  Report failure instead of returning NaN/Infinity as results.
    if any(isinstance(value, float) and not np.isfinite(value) for value in result.values()):
        raise FloatingPointError("non-finite physical or billing metrics")
    if any(not np.isfinite(value) for value in residuals.values()):
        raise FloatingPointError("non-finite physical residuals")
    return result


def replay_day(
    load_kwh: Sequence[float],
    pv_kwh: Sequence[float],
    prices: Sequence[float],
    ordinary_g: Sequence[float],
    target_energy: Sequence[float],
    initial_energy: float,
    storage_enabled: bool,
    *,
    feedback_rule: str = FEEDBACK_TARGET_INVENTORY,
    discharge_relax_delta: float = 0.0,
) -> dict[str, Any]:
    """Execute the approved target-inventory feedback against revealed inputs.

    ``load_kwh``, ``pv_kwh``, ``prices`` and ``ordinary_g`` have length H;
    ``target_energy`` has H+1 boundary values.  Slot k uses target_energy[k+1],
    never the target at the slot's start or any future actual observation.
    Inputs and their returned copies are not mutated or aliased.

    When storage is disabled, the initial state is preserved exactly, even if
    supplied targets differ.  Scenario orchestration owns the approved 6000 kWh
    initial condition and inter-day continuity.  A target may remain unmet;
    tracking error is diagnostic, not a hard physical constraint.

    This bill is ordinary settlement plus five-times emergency settlement.
    It contains no adjustment fees.  Q3/Q4.3 baseline has no adjustments;
    later policies with revisions must keep their version ledger separately.

    ``feedback_rule`` defaults to the approved target-inventory controller.
    ``cplus`` is selected only by an explicit official/experiment flag
    (Q2 production or a Q4.2 experiment entry). The shared default remains
    target-inventory so Q3/Q4.2/Q4.3 stay unchanged unless that flag is set.
    ``drelax`` stays experiment-only.
    """
    if feedback_rule not in FEEDBACK_RULES:
        raise ValueError(f"unknown feedback_rule: {feedback_rule}")
    try:
        relax_delta = float(discharge_relax_delta)
    except (TypeError, ValueError) as exc:
        raise ValueError("discharge_relax_delta must be a finite scalar") from exc
    if not np.isfinite(relax_delta) or relax_delta < 0.0:
        raise ValueError("discharge_relax_delta must be a nonnegative finite scalar")
    load = _vector(load_kwh, "load_kwh")
    horizon = load.size
    pv = _vector(pv_kwh, "pv_kwh", length=horizon)
    price = _vector(prices, "prices", length=horizon)
    g = _vector(ordinary_g, "ordinary_g", length=horizon)
    targets = _vector(target_energy, "target_energy", length=horizon + 1)
    for array, name in ((load, "load_kwh"), (pv, "pv_kwh"), (g, "ordinary_g")):
        _nonnegative(array, name)
    if np.any(price <= 0.0):
        raise ValueError("prices must be strictly positive under the approved applicability domain")
    _state_range(targets, "target_energy")
    try:
        initial = float(initial_energy)
    except (TypeError, ValueError) as exc:
        raise ValueError("initial_energy must be a finite scalar") from exc
    if not np.isfinite(initial):
        raise ValueError("initial_energy must be a finite scalar")
    _state_range(np.array([initial]), "initial_energy")
    if not isinstance(storage_enabled, (bool, np.bool_)):
        raise TypeError("storage_enabled must be a boolean")

    c = np.zeros(horizon, dtype=float)
    b = np.zeros(horizon, dtype=float)
    w = np.zeros(horizon, dtype=float)
    u = np.zeros(horizon, dtype=float)
    energy = np.empty(horizon + 1, dtype=float)
    energy[0] = initial
    for slot in range(horizon):
        state = float(energy[slot])
        target = float(targets[slot + 1])
        net = float(g[slot] + pv[slot] - load[slot])
        if not storage_enabled:
            w[slot] = max(net, 0.0)
            u[slot] = max(-net, 0.0)
        elif net >= 0.0:
            charge_cap = [
                net,
                SLOT_ENERGY_LIMIT_KWH,
                max((ENERGY_MAX_KWH - state) / ETA_CHARGE, 0.0),
            ]
            if feedback_rule != FEEDBACK_CPLUS:
                charge_cap.append(max((target - state) / ETA_CHARGE, 0.0))
            c[slot] = min(charge_cap)
            w[slot] = net - c[slot]
        else:
            discharge_target = target
            if feedback_rule == FEEDBACK_DRELAX:
                discharge_target = max(ENERGY_MIN_KWH, target - relax_delta)
            b[slot] = min(
                -net,
                SLOT_ENERGY_LIMIT_KWH,
                max(ETA_DISCHARGE * (state - ENERGY_MIN_KWH), 0.0),
                max(ETA_DISCHARGE * (state - discharge_target), 0.0),
            )
            u[slot] = -net - b[slot]
        energy[slot + 1] = state + ETA_CHARGE * c[slot] - b[slot] / ETA_DISCHARGE
    if not all(np.all(np.isfinite(values)) for values in (c, b, w, u, energy)):
        raise FloatingPointError("non-finite executed trajectory")
    metrics = _dispatch_metrics(load, pv, price, g, c, b, w, u, energy, targets,
                                storage_enabled=bool(storage_enabled))
    return {"g": g, "c": c, "b": b, "w": w, "u": u, "energy": energy,
            "target_energy": targets, "metrics": metrics}

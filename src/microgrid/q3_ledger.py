"""Independent Q3 accounting from full issued versions (no planner dependency).

Each record contains issued_at, input_cutoff, forecast_issued_at, and a full
current-contract-day q vector. Delivery boundaries are supplied explicitly so
the inherited 00:10 planning-row clock is not replaced with civil midnight.
"""
from __future__ import annotations

from datetime import datetime
import numpy as np


def _time(value):
    return datetime.fromisoformat(str(value))


def audit_versions(prices, slot_starts, versions, emergency, *, tolerance=1e-5):
    """Replay every change, reject illegal versions, and reconcile settlement.

    Refund is a signed negative cost. All other decomposed cost fields are
    positive costs. Records must include the original plan as version zero.
    Temporal metadata checks alone are not a future-data perturbation test.
    """
    p = np.asarray(prices, dtype=float)
    e = np.asarray(emergency, dtype=float)
    if p.ndim != 1 or not len(p) or e.shape != p.shape:
        raise ValueError("Prices and emergency must be equal nonempty vectors")
    if not np.isfinite(p).all() or np.any(p <= 0):
        raise ValueError("Fixed delivery prices must be finite and positive")
    if not np.isfinite(e).all() or np.any(e < 0):
        raise ValueError("Emergency purchase must be finite and nonnegative")
    if not np.isfinite(tolerance) or tolerance <= 0:
        raise ValueError("Tolerance must be finite and positive")
    starts = tuple(map(_time, slot_starts))
    if len(starts) != len(p) or any(b <= a for a, b in zip(starts, starts[1:])):
        raise ValueError("Delivery starts must be strictly increasing")
    if not versions:
        raise ValueError("Original plan is required")
    previous = None
    last_issue = None
    up = np.zeros_like(p)
    down = np.zeros_like(p)
    slot_revision_counts = np.zeros(len(p), dtype=int)
    events = []
    for index, record in enumerate(versions):
        issue = _time(record["issued_at"])
        if last_issue is not None and issue <= last_issue:
            raise ValueError("Versions must be issued in strictly increasing order")
        if _time(record["input_cutoff"]) > issue:
            raise ValueError("Future actual information cutoff")
        if _time(record["forecast_issued_at"]) > issue:
            raise ValueError("Future-issued forecast")
        q = np.array(record["q"], dtype=float, copy=True)
        if q.shape != p.shape or not np.isfinite(q).all() or np.any(q < 0):
            raise ValueError("Every version must cover exactly the current contract day")
        if previous is None:
            if issue > starts[0]:
                raise ValueError("Original plan was issued after first delivery")
            original = q.copy()
        else:
            delta = q - previous
            immutable = np.array([start < issue for start in starts])
            # Exact immutability: even a small change cannot rewrite a delivered slot.
            if np.any(delta[immutable] != 0):
                raise ValueError("Already delivered slot was revised")
            u, v = np.maximum(delta, 0), np.maximum(-delta, 0)
            up += u
            down += v
            slot_revision_counts += np.abs(delta) > tolerance
            events.append({
                "issued_at": record["issued_at"],
                "delta_up_kwh": u.tolist(), "delta_down_kwh": v.tolist(),
                "refund_yuan": float(-p @ v),
                "penalty_yuan": float(.5 * (p @ v)),
                "upward_cost_yuan": float(1.5 * (p @ u)),
                "net_adjustment_yuan": float(p @ (1.5*u-.5*v)),
            })
        previous = q
        last_issue = issue
    plan = float(p @ original)
    refund = float(-p @ down)
    penalty = float(.5 * (p @ down))
    upward = float(1.5 * (p @ up))
    adjustment = float(sum(event["net_adjustment_yuan"] for event in events))
    ordinary = plan + adjustment
    emergency_cost = float(5 * (p @ e))
    total = ordinary + emergency_cost
    path_identity_rhs = float(p @ previous + .5*(p @ (up+down)))
    decomposed_total = plan + refund + penalty + upward + emergency_cost
    residuals = {
        "path_identity_yuan": ordinary-path_identity_rhs,
        "accounting_identity_yuan": total-decomposed_total,
    }
    if any(abs(value) > tolerance for value in residuals.values()):
        raise ValueError(f"Blocking ledger identity mismatch: {residuals}")
    return {
        "original_plan_cost_yuan": plan, "refund_yuan": refund,
        "breach_penalty_yuan": penalty, "upward_adjustment_cost_yuan": upward,
        "net_adjustment_cost_yuan": adjustment,
        "ordinary_settlement_yuan": ordinary, "emergency_cost_yuan": emergency_cost,
        "total_cost_yuan": total, "emergency_kwh": float(e.sum()),
        "upward_adjusted_kwh": float(up.sum()),
        "downward_adjusted_kwh": float(down.sum()),
        "revision_events": len(events),
        "nonzero_slot_adjustments": int(slot_revision_counts.sum()),
        "max_adjustments_per_slot": int(slot_revision_counts.max()),
        "final_q": previous.tolist(), "events": events,
        "identity_residuals": residuals, "passed": True,
        "verification_scope": "version_metadata_and_accounting_only",
    }

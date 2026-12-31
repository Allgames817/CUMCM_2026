"""Causal-input, two-stage storage LP for day plans and purchase revisions.

The caller must supply forecasts available at the decision time, never a future
observation view. This module performs no I/O and has no access to observations,
dates, global experiment costs, or a random-number generator. The final state is
free within approved bounds unless the explicit Q1 terminal value is supplied.
"""

from __future__ import annotations

import time
import warnings
from typing import Any

import numpy as np
import scipy
from scipy.optimize import linprog
from scipy.sparse import coo_matrix, csr_matrix, hstack, vstack


ENERGY_MIN = 1200.0
ENERGY_MAX = 10800.0
ETA = 0.9
SLOT_LIMIT = 5000.0 / 6.0
ENERGY_TOLERANCE = 1e-5
DUAL_TOLERANCE = 1e-7
DECISION_BUDGET_SECONDS = 120.0


def _maximum(values: np.ndarray) -> float:
    return float(np.max(values, initial=0.0))


def _inputs(load_kwh, pv_kwh, prices, initial_energy, seed):
    arrays = [np.array(a, dtype=np.float64, copy=True) for a in
              (load_kwh, pv_kwh, prices)]
    if any(a.ndim != 1 for a in arrays):
        raise ValueError("load, PV and prices must be one-dimensional arrays")
    if len({a.size for a in arrays}) != 1 or not 1 <= arrays[0].size <= 288:
        raise ValueError("input lengths must agree and be between 1 and 288")
    if any(not np.isfinite(a).all() for a in arrays):
        raise ValueError("forecast inputs must be finite")
    if np.any(arrays[0] < 0) or np.any(arrays[1] < 0):
        raise ValueError("load and PV forecasts must be nonnegative")
    if np.any(arrays[2] <= 0):
        raise ValueError("nonpositive planning prices are outside this model")
    initial = float(initial_energy)
    if not np.isfinite(initial) or not ENERGY_MIN <= initial <= ENERGY_MAX:
        raise ValueError("initial_energy must lie in [1200, 10800] kWh")
    if (isinstance(seed, (bool, np.bool_)) or
            not isinstance(seed, (int, np.integer)) or
            not 0 <= int(seed) <= 2**31 - 1):
        raise ValueError("seed must be an integer in [0, 2**31-1]")
    return (*arrays, initial, int(seed))


def _editable_flags(previous_g, editable_mask, forecast_emergency):
    """Return (editable mask or None, whether forecast emergency columns are used)."""
    if previous_g is None:
        if editable_mask is not None:
            raise ValueError("editable_mask requires previous_g")
        return None, False
    m = len(previous_g)
    if editable_mask is None:
        editable = np.ones(m, dtype=bool)
    else:
        editable = np.asarray(editable_mask, dtype=bool)
        if editable.shape != (m,):
            raise ValueError("editable_mask must be a 1-D mask of the committed prefix")
    # Predicted emergency is only for frozen committed slots (K_r \ B_r).
    return editable, bool(forecast_emergency) and bool(np.any(~editable))


def _build_lp(load, pv, prices, initial, terminal_energy=None, previous_g=None,
              editable_mask=None, forecast_emergency=False):
    """Sparse variables are [g, c, b, w, E_after], then optional ê and tau."""
    h = len(load)
    slot = np.arange(h, dtype=np.int32)
    editable, use_e = _editable_flags(previous_g, editable_mask, forecast_emergency)
    # Bus balance: g - c + b - w (+ ê) = load - PV.
    row = [slot, slot, slot, slot, h + slot, h + slot, h + slot]
    col = [slot, h + slot, 2*h + slot, 3*h + slot,
           h + slot, 2*h + slot, 4*h + slot]
    val = [np.ones(h), -np.ones(h), np.ones(h), -np.ones(h),
           -ETA*np.ones(h), np.ones(h)/ETA, np.ones(h)]
    if h > 1:
        row.append(h + slot[1:])
        col.append(4*h + slot[:-1])
        val.append(-np.ones(h-1))
    a_eq = coo_matrix((np.concatenate(val),
                       (np.concatenate(row), np.concatenate(col))),
                      shape=(2*h, 5*h)).tocsr()
    b_eq = np.concatenate((load-pv, np.zeros(h)))
    b_eq[h] = initial
    a_ub = coo_matrix((np.ones(2*h),
                       (np.tile(slot, 2), np.concatenate((h+slot, 2*h+slot)))),
                      shape=(h, 5*h)).tocsr()
    b_ub = np.full(h, SLOT_LIMIT)
    lower = np.concatenate((np.zeros(4*h), np.full(h, ENERGY_MIN)))
    upper = np.concatenate((np.full(h, np.inf), np.full(2*h, SLOT_LIMIT),
                            np.full(h, np.inf), np.full(h, ENERGY_MAX)))
    primary = np.concatenate((prices, np.zeros(4*h)))
    secondary = np.concatenate((np.zeros(h), np.ones(2*h), np.zeros(2*h)))
    if terminal_energy is not None:
        # Append the equality without changing the existing annual matrix path.
        terminal_row = csr_matrix(([1.], ([0], [5*h-1])), shape=(1, 5*h))
        a_eq = vstack((a_eq, terminal_row), format="csr")
        b_eq = np.append(b_eq, terminal_energy)
    if previous_g is not None:
        frozen = np.flatnonzero(~editable)
        lower[frozen] = previous_g[frozen]
        upper[frozen] = previous_g[frozen]
    n_e = h if use_e else 0
    if use_e:
        eq_rows = a_eq.shape[0]
        e_eq = vstack((csr_matrix(np.eye(h)), csr_matrix((eq_rows-h, h))), format="csr")
        a_eq = hstack((a_eq, e_eq), format="csr")
        a_ub = hstack((a_ub, csr_matrix((a_ub.shape[0], h))), format="csr")
        e_upper = np.zeros(h)
        e_upper[np.flatnonzero(~editable)] = np.inf
        lower = np.concatenate((lower, np.zeros(h)))
        upper = np.concatenate((upper, e_upper))
        primary = np.concatenate((primary, 5.0*prices))
        secondary = np.concatenate((secondary, np.zeros(h)))
    n_core = 5*h + n_e
    if previous_g is not None:
        m = len(previous_g)
        committed = np.arange(m)
        # tau >= slope * (g - old_g); tau MUST have a free lower bound.
        a_eq = hstack((a_eq, csr_matrix((a_eq.shape[0], m))), format="csr")
        a_ub = hstack((a_ub, csr_matrix((a_ub.shape[0], m))), format="csr")
        rows = np.concatenate((committed, committed, m+committed, m+committed))
        cols = np.concatenate((committed, n_core+committed, committed, n_core+committed))
        vals = np.concatenate((.5*prices[:m], -np.ones(m), 1.5*prices[:m], -np.ones(m)))
        revision_rows = coo_matrix((vals, (rows, cols)), shape=(2*m, n_core+m)).tocsr()
        a_ub = vstack((a_ub, revision_rows), format="csr")
        b_ub = np.concatenate((b_ub, .5*prices[:m]*previous_g, 1.5*prices[:m]*previous_g))
        lower = np.concatenate((lower, np.full(m, -np.inf)))
        upper = np.concatenate((upper, np.full(m, np.inf)))
        primary[:m] = 0.
        primary = np.concatenate((primary, np.ones(m)))
        secondary = np.concatenate((secondary, np.zeros(m)))
    return primary, secondary, a_eq, b_eq, a_ub, b_ub, lower, upper, n_e, editable


def _primal_residual(x, a_eq, b_eq, a_ub, b_ub, lower, upper):
    return {
        "equality_max_abs": _maximum(np.abs(a_eq @ x - b_eq)),
        "inequality_violation_max": _maximum(a_ub @ x - b_ub),
        "lower_bound_violation_max": _maximum(lower-x),
        "upper_bound_violation_max": _maximum(x-upper),
    }


def _dual_certificate(result, objective, a_eq, b_eq, a_ub, b_ub,
                      lower, upper, absolute_gap_tolerance):
    """Independently check SciPy's marginal signs, stationarity and dual value.

    This is a floating-point KKT/primal-dual certificate, not an interval proof.
    HiGHS' MIP fields on an LP result are deliberately not used as LP bounds.
    """
    certificate: dict[str, Any] = {
        "kind": "independently_checked_floating_point_lp_duality",
        "available": False, "passed": False,
        "absolute_gap_tolerance": float(absolute_gap_tolerance),
        "stationarity_tolerance": DUAL_TOLERANCE,
    }
    try:
        x = np.asarray(result.x, dtype=float)
        ye = np.asarray(result.eqlin.marginals, dtype=float)
        yu = np.asarray(result.ineqlin.marginals, dtype=float)
        yl = np.asarray(result.lower.marginals, dtype=float)
        yh = np.asarray(result.upper.marginals, dtype=float)
        expected = [(x, objective.shape), (ye, b_eq.shape), (yu, b_ub.shape),
                    (yl, lower.shape), (yh, upper.shape)]
        if any(a.shape != shape or not np.isfinite(a).all()
               for a, shape in expected):
            return certificate
        finite_lower, finite_upper = np.isfinite(lower), np.isfinite(upper)
        # Free revision epigraph variables require masking BOTH infinite bounds.
        components = {
            "equality": float(b_eq @ ye),
            "inequality": float(b_ub @ yu),
            "lower_bound": float(lower[finite_lower] @ yl[finite_lower]),
            "upper_bound": float(upper[finite_upper] @ yh[finite_upper]),
        }
        dual = float(sum(components.values()))
        primal = float(objective @ x)
        stationarity = objective-a_eq.T @ ye-a_ub.T @ yu-yl-yh
        sign_violation = max(_maximum(yu), _maximum(-yl), _maximum(yh),
                             _maximum(np.abs(yl[~finite_lower])),
                             _maximum(np.abs(yh[~finite_upper])))
        primal_residual = _primal_residual(
            x, a_eq, b_eq, a_ub, b_ub, lower, upper)
        complementarity = max(
            _maximum(np.abs(yu*(b_ub-a_ub @ x))),
            _maximum(np.abs(yl[finite_lower]*(x[finite_lower]-lower[finite_lower]))),
            _maximum(np.abs(yh[finite_upper]*(upper[finite_upper]-x[finite_upper]))),
        )
        gap = primal-dual
        stationarity_max = _maximum(np.abs(stationarity))
        certificate.update({
            "available": True,
            "primal_objective": primal, "dual_objective": dual,
            "dual_objective_components": components,
            "primal_minus_dual": gap, "absolute_gap": abs(gap),
            "relative_gap": abs(gap)/max(1.0, abs(primal)),
            "stationarity_max_abs": stationarity_max,
            "dual_sign_violation_max": sign_violation,
            "complementarity_max_abs": complementarity,
            "primal_residuals": primal_residual,
            "passed": bool(
                max(primal_residual.values()) <= ENERGY_TOLERANCE
                and stationarity_max <= DUAL_TOLERANCE
                and sign_violation <= DUAL_TOLERANCE
                and abs(gap) <= absolute_gap_tolerance),
        })
    except (AttributeError, TypeError, ValueError, FloatingPointError) as error:
        certificate["unavailable_reason"] = str(error)
    return certificate


def _solve(objective, a_eq, b_eq, a_ub, b_ub, lower, upper, seed, deadline,
           gap_tolerance):
    remaining = deadline-time.perf_counter()
    record: dict[str, Any] = {"status": None, "success": False,
                              "time_limit_seconds": max(0.0, remaining)}
    if remaining <= 0:
        record.update(message="shared planning budget exhausted", exception=None)
        return None, record
    started = time.perf_counter()
    try:
        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always")
            result = linprog(
                objective, A_ub=a_ub, b_ub=b_ub, A_eq=a_eq, b_eq=b_eq,
                bounds=np.column_stack((lower, upper)), method="highs-ds",
                options={"time_limit": remaining, "presolve": True,
                         "primal_feasibility_tolerance": 1e-9,
                         "dual_feasibility_tolerance": 1e-9,
                         "random_seed": seed, "threads": 1, "parallel": False},
            )
        record.update({
            "status": int(result.status), "success": bool(result.success),
            "message": str(result.message), "iterations": int(result.nit or 0),
            "warnings": [str(w.message) for w in captured],
            "solver_objective": (float(result.fun) if result.fun is not None
                                 and np.isfinite(result.fun) else None),
            "certificate": _dual_certificate(
                result, objective, a_eq, b_eq, a_ub, b_ub,
                lower, upper, gap_tolerance),
        })
        return result, record
    except Exception as error:  # Solver/runtime errors must trigger an explicit policy fallback.
        record.update(message="solver raised an exception",
                      exception=f"{type(error).__name__}: {error}")
        return None, record
    finally:
        record["elapsed_seconds"] = time.perf_counter()-started


def _physical(g, c, b, w, energy, load, pv, e_hat=None):
    e_hat = np.zeros_like(g) if e_hat is None else np.asarray(e_hat, dtype=float)
    checks = {
        "balance_max_abs_kwh": _maximum(np.abs(g+pv+b+e_hat-load-c-w)),
        "state_max_abs_kwh": _maximum(np.abs(np.diff(energy)-ETA*c+b/ETA)),
        "nonnegative_violation_max_kwh": max(_maximum(-x) for x in (g, c, b, w, e_hat)),
        "energy_bound_violation_max_kwh": max(_maximum(ENERGY_MIN-energy),
                                               _maximum(energy-ENERGY_MAX)),
        "charge_bound_violation_max_kwh": _maximum(c-SLOT_LIMIT),
        "discharge_bound_violation_max_kwh": _maximum(b-SLOT_LIMIT),
        "triangle_violation_max_kwh": _maximum(c+b-SLOT_LIMIT),
        "mutual_exclusion_max_kwh": _maximum(np.minimum(c, b)),
    }
    checks["passed"] = bool(all(value <= ENERGY_TOLERANCE for value in checks.values()))
    return checks


def recover_storage(c, b, w):
    """Apply S-4/S-5 after validated nonnegative LP values (return new arrays)."""
    c, b, w = (np.asarray(a, dtype=float).copy() for a in (c, b, w))
    delta = np.minimum(c, b/(ETA*ETA))
    return c-delta, b-ETA*ETA*delta, w+(1-ETA*ETA)*delta


def _purchase_objective(g, prices, previous_g=None, e_hat=None):
    if previous_g is None:
        cost = float(prices @ g)
    else:
        m = len(previous_g)
        delta = np.asarray(g)[:m]-previous_g
        cost = float(prices[:m] @ (1.5*np.maximum(delta, 0.)-.5*np.maximum(-delta, 0.))
                     + prices[m:] @ np.asarray(g)[m:])
    if e_hat is not None:
        cost += float(5.0 * np.asarray(prices) @ np.asarray(e_hat, dtype=float))
    return cost


def _fallback(load, pv, initial, prices, diagnostics, reason, started,
              previous_g=None, terminal_energy=None, e_hat=None):
    h = len(load)
    g = np.maximum(load-pv, 0.0)
    if previous_g is not None:
        g[:len(previous_g)] = previous_g
    zero = np.zeros(h)
    if e_hat is None:
        e_hat = np.zeros(h)
    else:
        e_hat = np.asarray(e_hat, dtype=float).copy()
        e_hat = np.maximum(e_hat, 0.0)
    w = np.maximum(g+pv+e_hat-load, 0.0)
    energy = np.full(h+1, initial)
    diagnostics["degraded"] = True
    diagnostics["degraded_reasons"].append(reason)
    diagnostics["policy_status"] = "DEGRADED_NO_STORAGE_FALLBACK"
    diagnostics["result_usable"] = terminal_energy is None
    if previous_g is not None:
        diagnostics["policy_status"] = "DEGRADED_KEEP_PREVIOUS_PURCHASE_FALLBACK"
        diagnostics["fallback_is_policy_only"] = True
        diagnostics["forecast_balance_shortfall_kwh"] = float(np.maximum(load-pv-g-e_hat, 0.).sum())
        diagnostics["fallback_note"] = (
            "Previous ordinary commitments and constant actual-inventory targets are retained; "
            "forecast shortfalls are not a feasible optimization plan. The actual controller "
            "must purchase current emergency load deficits.")
    if terminal_energy is not None:
        diagnostics["policy_status"] = "Q1_OPTIMIZATION_UNAVAILABLE"
    diagnostics["final_cost"] = _purchase_objective(g, prices, previous_g, e_hat)
    diagnostics["final_physical"] = _physical(g, zero, zero, w, energy, load, pv, e_hat)
    diagnostics["elapsed_seconds"] = time.perf_counter()-started
    return {"g": g, "c": zero.copy(), "b": zero.copy(), "w": w, "e_hat": e_hat,
            "energy": energy, "diagnostics": diagnostics}


def plan_day(load_kwh: np.ndarray, pv_kwh: np.ndarray, prices: np.ndarray,
             initial_energy: float, seed: int, *, terminal_energy=None,
             previous_g=None, method="lp", primary_cost_cap=None,
             editable_mask=None, forecast_emergency=False) -> dict:
    """Return a forecast plan and numerical certificates, without executing it.

    Returns g/c/b/w (H kWh values), optional e_hat, energy (H+1 internal kWh
    states; first state is initial_energy), and a JSON-serializable diagnostics
    dictionary. Input domain errors raise ValueError. Optimization failures
    return the declared no-storage ordinary-purchase policy and mark it degraded.
    A physically checked secondary incumbent without an optimality certificate
    may be returned as SECONDARY_OPTIMUM_NOT_PROVEN, as the contract permits.

    The seed is explicitly forwarded to HiGHS with one thread and parallelism
    disabled. No Python/NumPy random draws occur. The caller is responsible for
    passing the experiment's CUMCM_RANDOM_SEED rather than merely setting it.
    previous_g may cover only the committed prefix of the horizon. Later slots
    are uncontracted planning variables and incur normal-price purchase cost.
    editable_mask, if given, must match that prefix: False entries freeze g to
    previous_g inside the LP. forecast_emergency then allows 5×-price predicted
    emergency only on those frozen committed slots; it is not an actual purchase.
    """
    started = time.perf_counter()
    load, pv, price, initial, seed = _inputs(
        load_kwh, pv_kwh, prices, initial_energy, seed)
    h = len(load)
    if terminal_energy is not None:
        terminal_energy = float(terminal_energy)
        if not np.isfinite(terminal_energy) or not ENERGY_MIN <= terminal_energy <= ENERGY_MAX:
            raise ValueError("terminal_energy must lie in [1200, 10800] kWh")
    if previous_g is not None:
        previous_g = np.array(previous_g, dtype=float, copy=True)
        if (previous_g.ndim != 1 or not 1 <= len(previous_g) <= h
                or not np.isfinite(previous_g).all() or np.any(previous_g < 0)):
            raise ValueError("previous_g must be a finite nonnegative nonempty horizon prefix")
    editable, use_e = _editable_flags(previous_g, editable_mask, forecast_emergency)
    if primary_cost_cap is not None:
        primary_cost_cap = float(primary_cost_cap)
        if not np.isfinite(primary_cost_cap):
            raise ValueError("primary_cost_cap must be finite")
    if method not in ("lp", "milp"):
        raise ValueError("method must be lp or milp")
    if method == "milp":
        if previous_g is not None and len(previous_g) != h:
            raise ValueError("Mixed committed/uncontracted horizon is supported by LP only")
        if use_e or (editable is not None and not bool(np.all(editable))):
            raise ValueError("Frozen purchases and forecast emergency are supported by LP only")
        from src.microgrid.certificate import solve_milp
        return solve_milp(load, pv, price, initial, seed,
                          terminal_energy=terminal_energy, previous_g=previous_g,
                          primary_cost_cap=primary_cost_cap,
                          budget_seconds=DECISION_BUDGET_SECONDS)
    baseline_cost = float(price @ np.maximum(load-pv, 0.0))
    if previous_g is not None:
        baseline_cost += float(price[:len(previous_g)] @ previous_g)
    cost_tolerance = max(0.01, 1e-6*max(1.0, abs(baseline_cost)))
    if use_e:
        kind = "block_revision_plus_forecast_emergency"
    elif previous_g is None:
        kind = "ordinary_purchase"
    elif len(previous_g) == h:
        kind = "net_revision_fee"
    else:
        kind = "incremental_revision_plus_uncontracted_normal_purchase"
    diagnostics: dict[str, Any] = {
        "planner": "two_stage_triangular_lp",
        "seed": seed, "seed_use": "HiGHS random_seed explicitly supplied",
        "numpy_rng_used": False, "python_rng_used": False,
        "method": "highs-ds", "threads": 1, "parallel": False,
        "numpy_version": np.__version__, "scipy_version": scipy.__version__,
        "horizon_slots": h, "initial_energy_kwh": initial,
        "terminal_condition": ("bounds_only_no_residual_value" if terminal_energy is None
                               else "fixed_terminal_energy"),
        "terminal_energy_kwh": terminal_energy,
        "objective_kind": kind,
        "committed_prefix_slots": 0 if previous_g is None else len(previous_g),
        "editable_committed_slots": None if editable is None else int(editable.sum()),
        "frozen_committed_slots": None if editable is None else int((~editable).sum()),
        "forecast_emergency_used": use_e,
        "result_usable": True,
        "input_scope": "caller_supplied_current_information_forecasts_only",
        "online_reference_cost": baseline_cost,
        "cost_tolerance": cost_tolerance,
        "energy_tolerance": ENERGY_TOLERANCE,
        "secondary_gap_tolerance_kwh": ENERGY_TOLERANCE,
        "time_budget_seconds_total": DECISION_BUDGET_SECONDS,
        "degraded": False, "degraded_reasons": [],
        "primary": {"status": None, "success": False, "message": "not run"},
        "secondary": {"status": None, "success": False, "message": "not run"},
    }
    (primary, secondary, a_eq, b_eq, a_ub, b_ub,
     lower, upper, n_e, editable) = _build_lp(
         load, pv, price, initial, terminal_energy, previous_g,
         editable_mask=editable, forecast_emergency=forecast_emergency)
    def fallback(reason):
        e_keep = np.zeros(h)
        if use_e and previous_g is not None:
            frozen = np.flatnonzero(~editable)
            e_keep[frozen] = np.maximum(load[frozen]-pv[frozen]-previous_g[frozen], 0.0)
        return _fallback(load, pv, initial, price, diagnostics, reason, started,
                         previous_g, terminal_energy, e_keep if use_e else None)
    deadline = started+DECISION_BUDGET_SECONDS
    first, diagnostics["primary"] = _solve(
        primary, a_eq, b_eq, a_ub, b_ub, lower, upper, seed, deadline, cost_tolerance)
    first_certificate = diagnostics["primary"].get("certificate", {})
    if (first is None or first.status != 0 or not first_certificate.get("passed", False)):
        return fallback("PRIMARY_OPTIMUM_NOT_PROVEN")

    def split_x(x):
        g, c, b, w = (x[i*h:(i+1)*h].copy() for i in range(4))
        energy = np.concatenate(([initial], x[4*h:5*h]))
        e_hat = x[5*h:6*h].copy() if n_e else np.zeros(h)
        return g, c, b, w, energy, e_hat

    primary_optimum = float(primary @ first.x)
    g0, _, _, _, _, e0 = split_x(np.asarray(first.x, dtype=float))
    first_actual_cost = _purchase_objective(g0, price, previous_g, e0 if n_e else None)
    diagnostics["primary"]["independent_purchase_objective"] = first_actual_cost
    diagnostics["primary"]["epigraph_objective_difference"] = primary_optimum-first_actual_cost
    if abs(primary_optimum-first_actual_cost) > cost_tolerance:
        return fallback("PRIMARY_EPIGRAPH_COST_INCONSISTENT")
    cost_cap = primary_optimum+cost_tolerance if primary_cost_cap is None else primary_cost_cap
    diagnostics["primary_optimum"] = primary_optimum
    diagnostics["primary_cost_cap"] = cost_cap
    if cost_cap > primary_optimum+cost_tolerance+1e-7:
        return fallback("PRIMARY_COST_CAP_EXCEEDS_APPROVED_TOLERANCE")
    second_a_ub = vstack((a_ub, csr_matrix(primary.reshape(1, -1))), format="csr")
    second_b_ub = np.append(b_ub, cost_cap)
    second, diagnostics["secondary"] = _solve(
        secondary, a_eq, b_eq, second_a_ub, second_b_ub, lower, upper,
        seed, deadline, ENERGY_TOLERANCE)
    if (second is None or second.status not in (0, 1) or second.x is None or
            np.asarray(second.x).shape != primary.shape or not np.isfinite(second.x).all()):
        return fallback("NO_QUALIFIED_SECONDARY_INCUMBENT")
    x = np.asarray(second.x, dtype=float).copy()
    raw_residual = _primal_residual(
        x, a_eq, b_eq, second_a_ub, second_b_ub, lower, upper)
    diagnostics["secondary"]["independent_primal_residuals"] = raw_residual
    if max(raw_residual.values()) > ENERGY_TOLERANCE:
        return fallback("SECONDARY_INCUMBENT_INFEASIBLE")

    g, c, b, w, energy, e_hat = split_x(x)
    if editable is not None:
        frozen = np.flatnonzero(~editable)
        drift = np.abs(g[frozen]-previous_g[frozen])
        if drift.size and float(drift.max()) > ENERGY_TOLERANCE:
            return fallback("FROZEN_PURCHASE_NOT_HELD")
        g[frozen] = previous_g[frozen]
        e_hat[np.flatnonzero(editable)] = 0.0
        e_hat[len(previous_g):] = 0.0
    # Only solver-roundoff negatives are projected; its size is logged.
    projection = max(_maximum(-a) for a in (g, c, b, w, e_hat))
    g, c, b, w, e_hat = (np.maximum(a, 0.0) for a in (g, c, b, w, e_hat))
    before = _physical(g, c, b, w, energy, load, pv, e_hat)
    before_cost = _purchase_objective(g, price, previous_g, e_hat if n_e else None)
    before_throughput = float(np.sum(c+b))
    recovered_c, recovered_b, recovered_w = recover_storage(c, b, w)
    after = _physical(g, recovered_c, recovered_b, recovered_w, energy, load, pv, e_hat)
    final_cost = _purchase_objective(g, price, previous_g, e_hat if n_e else None)
    if terminal_energy is not None:
        after["terminal_max_abs_kwh"] = abs(float(energy[-1])-terminal_energy)
        after["passed"] = bool(after["passed"] and after["terminal_max_abs_kwh"] <= ENERGY_TOLERANCE)
    diagnostics["recovery"] = {
        "formula": "delta=min(c,b/(eta_c*eta_d)); c-=delta; b-=eta_c*eta_d*delta; w+=(1-eta_c*eta_d)*delta",
        "nonnegative_projection_max_abs_kwh": projection,
        "before": before, "after": after,
        "cost_before": before_cost, "cost_after": final_cost,
        "g_change_max_abs_kwh": 0.0, "energy_change_max_abs_kwh": 0.0,
        "throughput_before_kwh": before_throughput,
        "throughput_after_kwh": float(np.sum(recovered_c+recovered_b)),
        "surplus_increase_kwh": float(np.sum(recovered_w-w)),
        "forecast_emergency_kwh": float(e_hat.sum()),
    }
    diagnostics["final_physical"] = after
    diagnostics["final_cost"] = final_cost
    diagnostics["primary_cost_increase"] = final_cost-primary_optimum
    diagnostics["primary_cost_cap_violation"] = max(0.0, final_cost-cost_cap)
    if (not after["passed"] or final_cost > cost_cap+1e-7 or
            projection > ENERGY_TOLERANCE):
        return fallback("FINAL_RECOVERY_OR_COST_CAP_CHECK_FAILED")
    second_certificate = diagnostics["secondary"].get("certificate", {})
    if second.status != 0 or not second_certificate.get("passed", False):
        diagnostics["degraded"] = True
        diagnostics["degraded_reasons"].append("SECONDARY_OPTIMUM_NOT_PROVEN")
        diagnostics["policy_status"] = "SECONDARY_OPTIMUM_NOT_PROVEN"
    else:
        diagnostics["policy_status"] = "TWO_STAGE_OPTIMUM_NUMERICALLY_CERTIFIED"
    diagnostics["elapsed_seconds"] = time.perf_counter()-started
    return {"g": g, "c": recovered_c, "b": recovered_b, "w": recovered_w,
            "e_hat": e_hat, "energy": energy, "diagnostics": diagnostics}

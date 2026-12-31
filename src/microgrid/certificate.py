"""Independent binary-mode MILP for approved storage-planner cross-checks.

The constraint assembly uses interleaved bus flows and every boundary state,
independently of planner._build_lp. Solver dual bounds are numerical MIP
certificates, not formal exact arithmetic proofs. No observations or I/O occur.
"""

from __future__ import annotations

import time
import warnings

import numpy as np
import scipy
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix, csr_matrix, vstack

from src.microgrid.planner import (
    ENERGY_MIN, ENERGY_MAX, SLOT_LIMIT, ETA, ENERGY_TOLERANCE,
    _inputs, _maximum, _physical, _fallback, _purchase_objective, recover_storage,
)


def _assemble(load, pv, prices, initial, terminal, previous):
    """Interleaved g/c/b/w, all E_0..E_H, binary z, optional free tau."""
    h = len(load)
    state_start, mode_start = 4*h, 5*h+1
    tau_start = 6*h+1
    size = tau_start+(h if previous is not None else 0)
    lo, hi = np.zeros(size), np.full(size, np.inf)
    lo[state_start:mode_start] = ENERGY_MIN
    hi[state_start:mode_start] = ENERGY_MAX
    lo[state_start] = hi[state_start] = initial
    if terminal is not None:
        lo[state_start+h] = hi[state_start+h] = terminal
    hi[mode_start:tau_start] = 1.
    integral = np.zeros(size, dtype=np.int32)
    integral[mode_start:tau_start] = 1
    objective, throughput = np.zeros(size), np.zeros(size)
    rows, columns, values, rhs_lower, rhs_upper = [], [], [], [], []

    def add(coefficients, lower=-np.inf, upper=np.inf):
        row_index = len(rhs_lower)
        for column, value in coefficients:
            rows.append(row_index)
            columns.append(column)
            values.append(value)
        rhs_lower.append(lower)
        rhs_upper.append(upper)

    for k in range(h):
        g, c, b, w = (4*k+j for j in range(4))
        e0, e1, z = state_start+k, state_start+k+1, mode_start+k
        hi[c] = hi[b] = SLOT_LIMIT
        add([(g, 1.), (c, -1.), (b, 1.), (w, -1.)], load[k]-pv[k], load[k]-pv[k])
        add([(e1, 1.), (e0, -1.), (c, -ETA), (b, 1./ETA)], 0., 0.)
        add([(c, 1.), (z, -SLOT_LIMIT)], upper=0.)
        add([(b, 1.), (z, SLOT_LIMIT)], upper=SLOT_LIMIT)
        throughput[c] = throughput[b] = 1.
        if previous is None:
            objective[g] = prices[k]
        else:
            tau = tau_start+k
            lo[tau] = -np.inf
            objective[tau] = 1.
            for multiplier in (.5, 1.5):
                slope = multiplier*prices[k]
                add([(g, slope), (tau, -1.)], upper=slope*previous[k])
    matrix = coo_matrix((values, (rows, columns)), shape=(len(rhs_lower), size)).tocsc()
    return (objective, throughput, matrix, np.asarray(rhs_lower), np.asarray(rhs_upper),
            lo, hi, integral)


def _residual(x, matrix, lower_rhs, upper_rhs, lower, upper, integrality):
    value = matrix @ x
    integer_values = x[integrality != 0]
    return {
        "constraint_lower_violation_max": _maximum(lower_rhs-value),
        "constraint_upper_violation_max": _maximum(value-upper_rhs),
        "lower_bound_violation_max": _maximum(lower-x),
        "upper_bound_violation_max": _maximum(x-upper),
        "binary_distance_max": _maximum(np.abs(integer_values-np.rint(integer_values))),
    }


def _solve_mip(objective, matrix, lower_rhs, upper_rhs, lower, upper,
               integrality, seed, deadline, absolute_tolerance, relative_limit):
    remaining = max(0., deadline-time.perf_counter())
    record = {"status": None, "success": False, "message": "shared planning budget exhausted",
              "time_limit_seconds": remaining}
    if remaining <= 0:
        return None, record
    started = time.perf_counter()
    try:
        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always")
            result = milp(
                objective, integrality=integrality, bounds=Bounds(lower, upper),
                constraints=LinearConstraint(matrix, lower_rhs, upper_rhs),
                options={"time_limit": remaining, "presolve": True,
                         "mip_rel_gap": 1e-6 if relative_limit is not None else 0.,
                         "random_seed": seed, "threads": 1, "parallel": False,
                         "mip_feasibility_tolerance": 1e-9,
                         "primal_feasibility_tolerance": 1e-9,
                         "dual_feasibility_tolerance": 1e-9},
            )
        record.update(status=int(result.status), success=bool(result.success),
                      message=str(result.message), warnings=[str(w.message) for w in captured])
        cert = {"kind": "independent_binary_mode_mip_bound", "available": False, "passed": False,
                "absolute_gap_tolerance": float(absolute_tolerance),
                "relative_gap_tolerance": relative_limit}
        x = getattr(result, "x", None)
        if x is not None and np.asarray(x).shape == objective.shape and np.isfinite(x).all():
            residual = _residual(x, matrix, lower_rhs, upper_rhs, lower, upper, integrality)
            primal = float(objective @ x)
            record["solver_objective"] = float(result.fun) if np.isfinite(result.fun) else None
            record["independent_primal_residuals"] = residual
            lower_bound = getattr(result, "mip_dual_bound", None)
            gap_relative = getattr(result, "mip_gap", None)
            if lower_bound is not None and gap_relative is not None and np.isfinite([lower_bound, gap_relative]).all():
                gap = primal-float(lower_bound)
                cert.update(available=True, primal_objective=primal, dual_objective=float(lower_bound),
                            primal_minus_dual=gap, absolute_gap=abs(gap), relative_gap=float(gap_relative),
                            primal_residuals=residual,
                            passed=bool(result.status == 0 and max(residual.values()) <= ENERGY_TOLERANCE
                                        and residual["binary_distance_max"] <= 1e-6
                                        and abs(gap) <= absolute_tolerance
                                        and (relative_limit is None or gap_relative <= relative_limit)))
            record["nodes"] = int(getattr(result, "mip_node_count", 0) or 0)
        record["certificate"] = cert
        return result, record
    except Exception as error:
        record.update(message="MILP solver raised an exception", exception=f"{type(error).__name__}: {error}")
        return None, record
    finally:
        record["elapsed_seconds"] = time.perf_counter()-started


def solve_milp(load_kwh, pv_kwh, prices, initial_energy, seed, *,
               terminal_energy=None, previous_g=None, primary_cost_cap=None,
               budget_seconds=120.0):
    """Solve both stages independently, optionally under the LP's common cap.

    The total budget covers both stages. A feasible secondary incumbent without
    its required absolute gap is explicit degradation, never minimum throughput.
    Q1 failure returns diagnostic arrays with result_usable=False.
    """
    started = time.perf_counter()
    load, pv, price, initial, seed = _inputs(load_kwh, pv_kwh, prices, initial_energy, seed)
    h = len(load)
    if terminal_energy is not None:
        terminal_energy = float(terminal_energy)
        if not np.isfinite(terminal_energy) or not ENERGY_MIN <= terminal_energy <= ENERGY_MAX:
            raise ValueError("terminal_energy must lie in [1200, 10800] kWh")
    if previous_g is not None:
        previous_g = np.array(previous_g, dtype=float, copy=True)
        if previous_g.shape != load.shape or not np.isfinite(previous_g).all() or np.any(previous_g < 0):
            raise ValueError("previous_g must be finite, nonnegative and match the horizon")
    if primary_cost_cap is not None and not np.isfinite(float(primary_cost_cap)):
        raise ValueError("primary_cost_cap must be finite")
    if not np.isfinite(budget_seconds) or budget_seconds < 0:
        raise ValueError("budget_seconds must be finite and nonnegative")
    reference = float(price @ np.maximum(load-pv, 0.))
    if previous_g is not None:
        reference += float(price @ previous_g)
    tolerance = max(.01, 1e-6*max(1., abs(reference)))
    diagnostics = {
        "planner": "independently_assembled_binary_mode_milp", "method": "highs-milp",
        "seed": seed, "seed_use": "HiGHS random_seed explicitly supplied", "threads": 1, "parallel": False,
        "numpy_rng_used": False, "python_rng_used": False,
        "numpy_version": np.__version__, "scipy_version": scipy.__version__,
        "horizon_slots": h, "initial_energy_kwh": initial,
        "terminal_condition": "bounds_only_no_residual_value" if terminal_energy is None else "fixed_terminal_energy",
        "terminal_energy_kwh": terminal_energy,
        "objective_kind": "ordinary_purchase" if previous_g is None else "net_revision_fee",
        "input_scope": "caller_supplied_current_information_forecasts_only",
        "online_reference_cost": reference, "cost_tolerance": tolerance,
        "energy_tolerance": ENERGY_TOLERANCE, "secondary_gap_tolerance_kwh": ENERGY_TOLERANCE,
        "time_budget_seconds_total": float(budget_seconds), "degraded": False, "degraded_reasons": [],
        "result_usable": True,
        "primary": {"status": None, "success": False, "message": "not run"},
        "secondary": {"status": None, "success": False, "message": "not run"},
    }

    def fallback(reason):
        return _fallback(load, pv, initial, price, diagnostics, reason, started,
                         previous_g, terminal_energy)

    primary, secondary, matrix, rhs_lo, rhs_hi, lo, hi, integral = _assemble(
        load, pv, price, initial, terminal_energy, previous_g)
    deadline = started+budget_seconds
    first, diagnostics["primary"] = _solve_mip(
        primary, matrix, rhs_lo, rhs_hi, lo, hi, integral, seed, deadline, tolerance, 1e-6)
    if first is None or not diagnostics["primary"].get("certificate", {}).get("passed", False):
        return fallback("PRIMARY_OPTIMUM_NOT_PROVEN")
    optimum = float(primary @ first.x)
    first_actual_cost = _purchase_objective(np.asarray(first.x)[:4*h:4], price, previous_g)
    diagnostics["primary"]["independent_purchase_objective"] = first_actual_cost
    diagnostics["primary"]["epigraph_objective_difference"] = optimum-first_actual_cost
    if abs(optimum-first_actual_cost) > tolerance:
        return fallback("PRIMARY_EPIGRAPH_COST_INCONSISTENT")
    cap = optimum+tolerance if primary_cost_cap is None else float(primary_cost_cap)
    diagnostics.update(primary_optimum=optimum, primary_cost_cap=cap)
    if cap > optimum+tolerance+1e-7:
        return fallback("PRIMARY_COST_CAP_EXCEEDS_APPROVED_TOLERANCE")
    second_matrix = vstack((matrix, csr_matrix(primary.reshape(1, -1))), format="csc")
    second_rhs_lo, second_rhs_hi = np.append(rhs_lo, -np.inf), np.append(rhs_hi, cap)
    second, diagnostics["secondary"] = _solve_mip(
        secondary, second_matrix, second_rhs_lo, second_rhs_hi, lo, hi,
        integral, seed, deadline, ENERGY_TOLERANCE, None)
    if (second is None or second.status not in (0, 1) or second.x is None
            or np.asarray(second.x).shape != primary.shape or not np.isfinite(second.x).all()):
        return fallback("NO_QUALIFIED_SECONDARY_INCUMBENT")
    x = np.asarray(second.x)
    residual = _residual(x, second_matrix, second_rhs_lo, second_rhs_hi, lo, hi, integral)
    if max(residual.values()) > ENERGY_TOLERANCE or residual["binary_distance_max"] > 1e-6:
        return fallback("SECONDARY_INCUMBENT_INFEASIBLE")
    g, c, b, w = [x[i:4*h:4].copy() for i in range(4)]
    energy = x[4*h:5*h+1].copy()
    projection = max(_maximum(-a) for a in (g, c, b, w))
    g, c, b, w = [np.maximum(a, 0.) for a in (g, c, b, w)]
    before = _physical(g, c, b, w, energy, load, pv)
    before_cost = _purchase_objective(g, price, previous_g)
    rc, rb, rw = recover_storage(c, b, w)
    after = _physical(g, rc, rb, rw, energy, load, pv)
    if terminal_energy is not None:
        after["terminal_max_abs_kwh"] = abs(float(energy[-1])-terminal_energy)
        after["passed"] = bool(after["passed"] and after["terminal_max_abs_kwh"] <= ENERGY_TOLERANCE)
    final_cost = _purchase_objective(g, price, previous_g)
    diagnostics["recovery"] = {
        "before": before, "after": after, "cost_before": before_cost, "cost_after": final_cost,
        "nonnegative_projection_max_abs_kwh": projection,
        "g_change_max_abs_kwh": 0., "energy_change_max_abs_kwh": 0.,
        "throughput_before_kwh": float(np.sum(c+b)), "throughput_after_kwh": float(np.sum(rc+rb)),
        "surplus_increase_kwh": float(np.sum(rw-w)),
    }
    diagnostics.update(final_physical=after, final_cost=final_cost,
                       primary_cost_increase=final_cost-optimum,
                       primary_cost_cap_violation=max(0., final_cost-cap))
    if not after["passed"] or final_cost > cap+1e-7 or projection > ENERGY_TOLERANCE:
        return fallback("FINAL_RECOVERY_OR_COST_CAP_CHECK_FAILED")
    if second.status != 0 or not diagnostics["secondary"].get("certificate", {}).get("passed", False):
        diagnostics["degraded"] = True
        diagnostics["degraded_reasons"].append("SECONDARY_OPTIMUM_NOT_PROVEN")
        diagnostics["policy_status"] = "SECONDARY_OPTIMUM_NOT_PROVEN"
    else:
        diagnostics["policy_status"] = "TWO_STAGE_OPTIMUM_NUMERICALLY_CERTIFIED"
    diagnostics["elapsed_seconds"] = time.perf_counter()-started
    return {"g": g, "c": rc, "b": rb, "w": rw, "energy": energy, "diagnostics": diagnostics}

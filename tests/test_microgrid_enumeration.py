"""EXP-SMALL: enumerate every binary mode, using an independent LP assembly.

Every case is a constructed structural fixture, NOT competition observations.
Both the free-terminal annual interface and explicitly cyclic Q1 interface
are checked, with ordinary and negative-valued net-revision objectives.
"""

import itertools
import unittest
import warnings

import numpy as np
from scipy.optimize import OptimizeWarning, linprog

from src.microgrid.planner import plan_day
from src.microgrid.certificate import solve_milp


SEED = 20260910


def _mode_problem(load, pv, prices, initial_energy, mode, terminal_energy=None, previous_g=None):
    """Interleaved g/c/b/w, then all H+1 E states; no planner builders used."""
    h = len(load)
    variables = 5*h+1+(h if previous_g is not None else 0)
    balance_rows = []
    right_sides = []
    bounds = []
    cost = np.zeros(variables)
    throughput = np.zeros(variables)
    inequality_rows, inequality_rhs = [], []
    for k in range(h):
        g, c, b, w = (4*k+j for j in range(4))
        e_before, e_after = 4*h+k, 4*h+k+1
        row = np.zeros(variables)
        row[g], row[c], row[b], row[w] = 1., -1., 1., -1.
        balance_rows.append(row)
        right_sides.append(float(load[k]-pv[k]))
        row = np.zeros(variables)
        row[e_after], row[e_before], row[c], row[b] = 1., -1., -.9, 1/.9
        balance_rows.append(row)
        right_sides.append(0.)
        # mode=1 allows charging; mode=0 allows discharging. Idle is in both.
        bounds.extend([(0., None), (0., 5000/6 if mode[k] else 0.),
                       (0., 0. if mode[k] else 5000/6), (0., None)])
        if previous_g is None:
            cost[g] = prices[k]
        else:
            tau = 5*h+1+k
            cost[tau] = 1.
            for slope in (.5*prices[k], 1.5*prices[k]):
                row = np.zeros(variables)
                row[g], row[tau] = slope, -1.
                inequality_rows.append(row)
                inequality_rhs.append(slope*previous_g[k])
        throughput[c] = throughput[b] = 1.
    bounds.append((initial_energy, initial_energy))
    bounds.extend([(1200., 10800.)]*h)
    if terminal_energy is not None:
        bounds[-1] = (terminal_energy, terminal_energy)
    if previous_g is not None:
        bounds.extend([(None, None)]*h)
    return (cost, throughput, np.vstack(balance_rows), np.asarray(right_sides), bounds,
            np.asarray(inequality_rows).reshape(-1, variables), np.asarray(inequality_rhs))


def _solve_mode(problem, *, cost_cap=None):
    cost, throughput, matrix, rhs, bounds, inequality, inequality_rhs = problem
    if cost_cap is not None:
        inequality = np.vstack((inequality, cost))
        inequality_rhs = np.append(inequality_rhs, cost_cap)
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=OptimizeWarning,
                                message="Unrecognized options detected.*")
        return linprog(
            cost if cost_cap is None else throughput,
            A_eq=matrix, b_eq=rhs, bounds=bounds,
            A_ub=inequality if len(inequality_rhs) else None,
            b_ub=inequality_rhs if len(inequality_rhs) else None,
            # Independent formulation also uses the alternate HiGHS LP algorithm.
            method="highs-ipm",
            options={"random_seed": SEED, "threads": 1, "parallel": False,
                     "primal_feasibility_tolerance": 1e-9,
                     "dual_feasibility_tolerance": 1e-9,
                     "ipm_optimality_tolerance": 1e-10, "time_limit": 10.},
        )


class EnumeratedModeTests(unittest.TestCase):
    def compare_with_enumeration(self, load, pv, prices, initial_energy, *,
                                 terminal_energy=None, previous_g=None, compare_milp=False):
        load, pv, prices = [np.asarray(v, dtype=float) for v in (load, pv, prices)]
        h = len(load)
        self.assertIn(h, range(1, 5))
        modes = list(itertools.product((0, 1), repeat=h))
        self.assertEqual(len(modes), 2**h)
        problems = [_mode_problem(load, pv, prices, initial_energy, mode,
                                  terminal_energy, previous_g) for mode in modes]
        first_results = [_solve_mode(problem) for problem in problems]
        # Without an upper grid bound, even the all-idle action is feasible.
        self.assertTrue(all(r.status in (0, 2) for r in first_results),
                        [(mode, r.status, r.message) for mode, r in zip(modes, first_results)])
        global_cost = min(float(r.fun) for r in first_results if r.status == 0)
        reference = float(prices @ np.maximum(load-pv, 0.))
        if previous_g is not None:
            reference += float(prices @ previous_g)
        epsilon_cost = max(.01, 1e-6*max(1., abs(reference)))
        common_cap = global_cost+epsilon_cost
        # Crucially use ONE global optimum cap, never each mode's own optimum.
        second_results = [_solve_mode(problem, cost_cap=common_cap) for problem in problems]
        self.assertTrue(all(r.status in (0, 2) for r in second_results),
                        [(mode, r.status, r.message) for mode, r in zip(modes, second_results)])
        feasible = [(problem, result) for problem, result in zip(problems, second_results)
                    if result.status == 0]
        self.assertTrue(feasible)
        global_throughput = min(float(result.fun) for _, result in feasible)
        for problem, result in feasible:
            cost, throughput, matrix, rhs, _, _, _ = problem
            self.assertLessEqual(float(cost @ result.x), common_cap+1e-7)
            np.testing.assert_allclose(matrix @ result.x, rhs, rtol=0, atol=1e-5)
            self.assertAlmostEqual(float(throughput @ result.x), float(result.fun), places=7)

        production = plan_day(load, pv, prices, initial_energy, SEED,
                              terminal_energy=terminal_energy, previous_g=previous_g)
        diag = production["diagnostics"]
        self.assertFalse(diag["degraded"], diag)
        self.assertTrue(diag["primary"]["certificate"]["passed"], diag)
        self.assertTrue(diag["secondary"]["certificate"]["passed"], diag)
        self.assertLessEqual(abs(diag["primary_optimum"]-global_cost), 1e-7)
        self.assertLessEqual(abs(diag["primary_cost_cap"]-common_cap), 1e-7)
        production_throughput = float(np.sum(production["c"]+production["b"]))
        self.assertLessEqual(abs(production_throughput-global_throughput), 1e-5,
                             (production_throughput, global_throughput, modes))
        if previous_g is None:
            independent_cost = float(prices @ production["g"])
        else:
            change = production["g"]-previous_g
            independent_cost = float(prices @ (1.5*np.maximum(change, 0.)-.5*np.maximum(-change, 0.)))
        self.assertLessEqual(independent_cost, common_cap+1e-7)
        self.assertTrue(np.all(np.minimum(production["c"], production["b"]) <= 1e-5))
        self.assertEqual(float(production["energy"][0]), initial_energy)
        if terminal_energy is not None:
            self.assertLessEqual(abs(float(production["energy"][-1])-terminal_energy), 1e-5)
        if compare_milp:
            mip = solve_milp(load, pv, prices, initial_energy, SEED, terminal_energy=terminal_energy,
                             previous_g=previous_g, primary_cost_cap=common_cap)
            md = mip["diagnostics"]
            self.assertFalse(md["degraded"], md)
            self.assertTrue(md["primary"]["certificate"]["passed"], md)
            self.assertTrue(md["secondary"]["certificate"]["passed"], md)
            self.assertLessEqual(abs(md["primary_optimum"]-global_cost), 1e-7)
            self.assertLessEqual(abs(np.sum(mip["c"]+mip["b"])-global_throughput), 1e-5)
        return global_cost, global_throughput, production

    def test_h1_nondefault_initial_inventory_and_free_terminal(self):
        cost, _, result = self.compare_with_enumeration([100.], [0.], [2.], 1300.)
        self.assertAlmostEqual(cost, 20., places=7)
        self.assertLess(result["energy"][-1], 1201.)

    def test_h2_round_trip_loss_and_time_arbitrage(self):
        cost, _, _ = self.compare_with_enumeration([0., 100.], [0., 0.], [1., 3.], 1200.)
        self.assertAlmostEqual(cost, 100/.81, places=6)

    def test_h3_surplus_then_demand_and_partial_initial_inventory(self):
        cost, _, _ = self.compare_with_enumeration(
            [30., 400., 200.], [700., 0., 0.], [.4, .8, 1.2], 1500.)
        self.assertAlmostEqual(cost, 0., places=6)

    def test_h4_full_initial_state_surplus_and_discharge_power_limit(self):
        cost, _, _ = self.compare_with_enumeration(
            [1000., 0., 800., 300.], [0., 1200., 0., 0.], [.5, .8, 1.1, .3], 10800.)
        self.assertAlmostEqual(cost, .5*(1000.-5000./6), places=6)

    def test_h4_all_surplus_has_zero_optimal_throughput(self):
        cost, throughput, _ = self.compare_with_enumeration(
            [0.]*4, [2000., 1000., 500., 4000.], [1., 2., 3., 4.], 10800.)
        self.assertAlmostEqual(cost, 0., places=7)
        self.assertAlmostEqual(throughput, 0., places=7)

    def test_h4_flat_price_no_solar_empty_store(self):
        cost, throughput, _ = self.compare_with_enumeration(
            [100., 200., 300., 400.], [0.]*4, [1.]*4, 1200.)
        self.assertAlmostEqual(cost, 1000., places=7)
        self.assertAlmostEqual(throughput, 0., places=7)

    def test_h1_to_h4_cyclic_and_revision_exact_mode_certificates(self):
        # Seeded artificial fixtures; generated here, never official observations.
        rng = np.random.default_rng(SEED)
        for h in range(1, 5):
            load = rng.uniform(50., 700., h)
            pv = rng.uniform(0., 500., h)
            prices = rng.uniform(.3, 2., h)
            old = rng.uniform(200., 1000., h)
            for terminal in (None, 6000.):
                for previous in (None, old):
                    with self.subTest(h=h, terminal=terminal, revision=previous is not None):
                        self.compare_with_enumeration(load, pv, prices, 6000.,
                                                      terminal_energy=terminal, previous_g=previous,
                                                      compare_milp=True)


if __name__ == "__main__":
    unittest.main()

"""Independent hand-calculable planner tests; no official observations used."""

import json
import unittest
from unittest.mock import patch

import numpy as np

from src.microgrid import planner
from src.microgrid import certificate


SEED = 20260910


class PlannerTests(unittest.TestCase):
    def assert_certified(self, result):
        diag = result["diagnostics"]
        self.assertFalse(diag["degraded"], diag)
        self.assertTrue(diag["final_physical"]["passed"], diag)
        self.assertEqual(diag["primary"]["status"], 0)
        self.assertEqual(diag["secondary"]["status"], 0)
        for stage, gap in (("primary", diag["cost_tolerance"]),
                           ("secondary", planner.ENERGY_TOLERANCE)):
            certificate = diag[stage]["certificate"]
            self.assertTrue(certificate["passed"], certificate)
            self.assertLessEqual(certificate["absolute_gap"], gap)
            self.assertLessEqual(certificate["stationarity_max_abs"], planner.DUAL_TOLERANCE)
        self.assertLessEqual(diag["primary_cost_increase"], diag["cost_tolerance"]+1e-7)
        json.dumps(diag, allow_nan=False)

    def test_empty_store_single_slot_hand_solution_and_dual(self):
        result = planner.plan_day(np.array([100.]), np.array([0.]),
                                  np.array([2.]), 1200., SEED)
        self.assert_certified(result)
        # The approved secondary objective does not penalize surplus purchases:
        # g=100.005 and w=0.005 are possible at the 200.01 cost cap with zero
        # throughput. Check the primary hand solution and the declared budget,
        # not an unapproved third objective choosing a particular daily plan.
        self.assertGreaterEqual(result["g"][0], 100.-1e-7)
        self.assertLessEqual(result["g"][0], 100.005+1e-7)
        np.testing.assert_allclose(result["energy"], [1200., 1200.], atol=1e-7)
        self.assertAlmostEqual(result["diagnostics"]["primary_optimum"], 200., places=7)
        self.assertAlmostEqual(result["diagnostics"]["primary"]["certificate"]["dual_objective"],
                               200., places=7)

    def test_nondefault_initial_state_and_free_terminal(self):
        result = planner.plan_day(np.array([100.]), np.array([0.]),
                                  np.array([1.]), 1300., SEED)
        self.assert_certified(result)
        self.assertAlmostEqual(result["diagnostics"]["primary_optimum"], 10., places=7)
        # Secondary throughput reduction may spend the declared 0.01 cost tolerance.
        self.assertGreaterEqual(result["b"][0], 89.99-1e-7)
        self.assertAlmostEqual(result["energy"][0], 1300.)
        self.assertLess(result["energy"][-1], 1201.)

    def test_cheap_then_expensive_two_slot_arbitrage(self):
        result = planner.plan_day(np.array([0., 100.]), np.zeros(2),
                                  np.array([1., 3.]), 1200., SEED)
        self.assert_certified(result)
        expected = 100./(.9*.9)
        self.assertAlmostEqual(result["diagnostics"]["primary_optimum"], expected, places=6)
        self.assertGreater(result["c"][0], 120.)
        self.assertGreater(result["b"][1], 99.9)
        self.assertLess(result["g"][1], .02)

    def test_surplus_full_store_is_disposed_without_purchase(self):
        result = planner.plan_day(np.array([0., 0.]), np.array([10000., 15000.]),
                                  np.array([1., 2.]), 10800., SEED)
        self.assert_certified(result)
        np.testing.assert_allclose(result["g"], 0., atol=1e-7)
        np.testing.assert_allclose(result["c"]+result["b"], 0., atol=1e-7)
        np.testing.assert_allclose(result["w"], [10000., 15000.], atol=1e-7)
        np.testing.assert_allclose(result["energy"], 10800., atol=1e-7)

    def test_discharge_power_limit_is_bus_energy_not_5000_kwh(self):
        result = planner.plan_day(np.array([2000.]), np.array([0.]),
                                  np.array([1.]), 10800., SEED)
        self.assert_certified(result)
        self.assertAlmostEqual(result["diagnostics"]["primary_optimum"],
                               2000.-5000./6., places=6)
        self.assertLessEqual(result["b"][0], 5000./6.+1e-7)

    def test_recovery_both_branches_preserves_state_bus_and_cost(self):
        c = np.array([10., 1., 0.])
        b = np.array([8.1, 5., 0.])
        w = np.array([0., 2., 3.])
        recovered_c, recovered_b, recovered_w = planner.recover_storage(c, b, w)
        np.testing.assert_allclose(.9*c-b/.9, .9*recovered_c-recovered_b/.9, atol=1e-12)
        np.testing.assert_allclose(c+w-b, recovered_c+recovered_w-recovered_b, atol=1e-12)
        np.testing.assert_allclose(np.minimum(recovered_c, recovered_b), 0., atol=1e-12)
        np.testing.assert_allclose(recovered_w, [1.9, 2.19, 3.], atol=1e-12)
        self.assertLessEqual(float(np.sum(recovered_c+recovered_b)), float(np.sum(c+b)))
        np.testing.assert_array_equal(c, [10., 1., 0.])

    def test_same_seed_reproduces_and_does_not_modify_input(self):
        load = np.array([100., 200., 20., 150.])
        pv = np.array([0., 300., 100., 0.])
        price = np.array([.4, .6, .8, 1.2])
        before = [x.copy() for x in (load, pv, price)]
        first = planner.plan_day(load, pv, price, 1400., SEED)
        second = planner.plan_day(load, pv, price, 1400., SEED)
        self.assert_certified(first)
        self.assert_certified(second)
        for key in ("g", "c", "b", "w", "energy"):
            np.testing.assert_array_equal(first[key], second[key])
        for old, new in zip(before, (load, pv, price)):
            np.testing.assert_array_equal(old, new)
        self.assertEqual(first["diagnostics"]["seed"], SEED)

    def test_full_144_slot_synthetic_scale_and_independent_energy_account(self):
        # Constructed numerical-scale fixture, not a claimed official-data result.
        load = np.tile([400., 300., 500., 800., 200., 600.], 24)
        pv = np.tile([0., 100., 0., 900., 500., 0.], 24)
        price = np.tile([.4, .5, .6, 1.1, .9, .7], 24)
        result = planner.plan_day(load, pv, price, 3200.1, SEED)
        self.assert_certified(result)
        self.assertEqual(result["g"].shape, (144,))
        self.assertEqual(result["energy"].shape, (145,))
        independent_energy = np.r_[3200.1,
            3200.1+np.cumsum(.9*result["c"]-result["b"]/.9)]
        np.testing.assert_allclose(independent_energy, result["energy"], atol=1e-5, rtol=0.)
        np.testing.assert_allclose(result["g"]+pv+result["b"],
                                   load+result["c"]+result["w"], atol=1e-5, rtol=0.)
        self.assertTrue(np.all(result["c"]+result["b"] <= 5000./6.+1e-5))

    def test_solver_exception_returns_explicit_feasible_fallback(self):
        with patch.object(planner, "linprog", side_effect=RuntimeError("test failure")):
            result = planner.plan_day(np.array([10., 0.]), np.array([0., 20.]),
                                      np.ones(2), 4321., SEED)
        self.assertTrue(result["diagnostics"]["degraded"])
        self.assertEqual(result["diagnostics"]["policy_status"], "DEGRADED_NO_STORAGE_FALLBACK")
        np.testing.assert_array_equal(result["g"], [10., 0.])
        np.testing.assert_array_equal(result["w"], [0., 20.])
        np.testing.assert_array_equal(result["energy"], [4321.]*3)
        self.assertTrue(result["diagnostics"]["final_physical"]["passed"])
        json.dumps(result["diagnostics"], allow_nan=False)

    def test_shared_budget_exhaustion_returns_fallback_without_solver(self):
        with patch.object(planner, "DECISION_BUDGET_SECONDS", 0.), \
                patch.object(planner, "linprog") as solve:
            result = planner.plan_day(np.array([10.]), np.array([0.]),
                                      np.ones(1), 1200., SEED)
        solve.assert_not_called()
        self.assertTrue(result["diagnostics"]["degraded"])
        self.assertEqual(result["diagnostics"]["primary"]["status"], None)

    def test_explicit_solver_seed_and_sequential_budget(self):
        original = planner.linprog
        options = []

        def inspect(*args, **kwargs):
            options.append(kwargs["options"].copy())
            return original(*args, **kwargs)

        with patch.object(planner, "linprog", side_effect=inspect):
            result = planner.plan_day(np.array([10.]), np.array([0.]),
                                      np.ones(1), 1200., 17)
        self.assert_certified(result)
        self.assertEqual(len(options), 2)
        self.assertTrue(all(o["random_seed"] == 17 and o["threads"] == 1 and
                            o["parallel"] is False for o in options))
        self.assertGreater(options[0]["time_limit"], options[1]["time_limit"])

    def test_dual_tampering_is_detected_and_cannot_claim_optimal(self):
        original = planner.linprog

        def corrupt(*args, **kwargs):
            result = original(*args, **kwargs)
            result.eqlin.marginals[:] = 123.
            return result

        with patch.object(planner, "linprog", side_effect=corrupt):
            result = planner.plan_day(np.array([10.]), np.array([0.]),
                                      np.ones(1), 1200., SEED)
        self.assertTrue(result["diagnostics"]["degraded"])
        self.assertFalse(result["diagnostics"]["primary"]["certificate"]["passed"])
        self.assertIn("PRIMARY_OPTIMUM_NOT_PROVEN", result["diagnostics"]["degraded_reasons"])

    def test_feasible_secondary_timeout_is_marked_unproven(self):
        original = planner.linprog
        calls = []

        def stop_second(*args, **kwargs):
            result = original(*args, **kwargs)
            calls.append(None)
            if len(calls) == 2:
                result.status = 1
                result.success = False
                result.message = "synthetic timeout after feasible incumbent"
            return result

        with patch.object(planner, "linprog", side_effect=stop_second):
            result = planner.plan_day(np.array([10.]), np.array([0.]),
                                      np.ones(1), 1200., SEED)
        self.assertTrue(result["diagnostics"]["degraded"])
        self.assertEqual(result["diagnostics"]["policy_status"], "SECONDARY_OPTIMUM_NOT_PROVEN")
        self.assertTrue(result["diagnostics"]["final_physical"]["passed"])

    def test_invalid_input_domain_raises_instead_of_inventing_data(self):
        invalid = [([1.], [0.], [0.], 1200., SEED),
                   ([1.], [0.], [-1.], 1200., SEED),
                   ([1.], [0.], [1.], 1199., SEED),
                   ([np.nan], [0.], [1.], 1200., SEED),
                   ([1., 2.], [0.], [1.], 1200., SEED),
                   ([-1.], [0.], [1.], 1200., SEED),
                   ([[1.]], [[0.]], [[1.]], 1200., SEED),
                   ([1.], [0.], [1.], 1200., True)]
        for args in invalid:
            with self.subTest(args=args), self.assertRaises(ValueError):
                planner.plan_day(*args)

    def test_q1_cyclic_terminal_prevents_spending_initial_inventory(self):
        result = planner.plan_day([100.], [0.], [2.], 6000., SEED, terminal_energy=6000.)
        self.assert_certified(result)
        self.assertAlmostEqual(result["diagnostics"]["primary_optimum"], 200., places=7)
        self.assertAlmostEqual(result["energy"][-1], 6000., places=7)

    def test_revision_negative_epigraph_and_free_bound_duality(self):
        result = planner.plan_day([100.], [0.], [2.], 1200., SEED, previous_g=[200.])
        self.assert_certified(result)
        diag = result["diagnostics"]
        self.assertEqual(diag["objective_kind"], "net_revision_fee")
        self.assertAlmostEqual(diag["primary_optimum"], -100., places=7)
        self.assertAlmostEqual(diag["online_reference_cost"], 600., places=7)
        self.assertLess(diag["final_cost"], -99.9)
        self.assertTrue(np.isfinite(list(diag["primary"]["certificate"]["dual_objective_components"].values())).all())

    def test_revision_increase_uses_one_point_five_price_without_rebilling(self):
        result = planner.plan_day([100.], [0.], [2.], 1200., SEED, previous_g=[20.])
        self.assert_certified(result)
        self.assertAlmostEqual(result["diagnostics"]["primary_optimum"], 240., places=7)

    def test_revision_fallback_retains_commitment_and_marks_forecast_gap(self):
        with patch.object(planner, "linprog", side_effect=RuntimeError("constructed fault")):
            result = planner.plan_day([100.], [0.], [2.], 6000., SEED, previous_g=[20.])
        diag = result["diagnostics"]
        self.assertEqual(diag["policy_status"], "DEGRADED_KEEP_PREVIOUS_PURCHASE_FALLBACK")
        self.assertTrue(diag["result_usable"])
        self.assertTrue(diag["fallback_is_policy_only"])
        self.assertFalse(diag["final_physical"]["passed"])
        self.assertEqual(diag["forecast_balance_shortfall_kwh"], 80.)
        self.assertEqual(diag["final_cost"], 0.)
        np.testing.assert_array_equal(result["g"], [20.])
        np.testing.assert_array_equal(result["energy"], [6000., 6000.])

    def test_q1_failure_does_not_publish_fallback_as_model_result(self):
        with patch.object(planner, "DECISION_BUDGET_SECONDS", 0.):
            result = planner.plan_day([100.], [0.], [2.], 6000., SEED, terminal_energy=6000.)
        self.assertFalse(result["diagnostics"]["result_usable"])
        self.assertEqual(result["diagnostics"]["policy_status"], "Q1_OPTIMIZATION_UNAVAILABLE")

    def test_revision_dual_detects_nonzero_free_lower_multiplier(self):
        original = planner.linprog

        def corrupt(*args, **kwargs):
            result = original(*args, **kwargs)
            result.lower.marginals[-1] = 1.
            return result

        with patch.object(planner, "linprog", side_effect=corrupt):
            result = planner.plan_day([100.], [0.], [2.], 1200., SEED, previous_g=[200.])
        self.assertFalse(result["diagnostics"]["primary"]["certificate"]["passed"])

    def test_milp_shared_cap_and_revision_objective(self):
        lp = planner.plan_day([100., 0.], [0., 100.], [2., 1.], 6000., SEED,
                              terminal_energy=6000., previous_g=[200., 0.])
        mip = planner.plan_day([100., 0.], [0., 100.], [2., 1.], 6000., SEED,
                               terminal_energy=6000., previous_g=[200., 0.], method="milp",
                               primary_cost_cap=lp["diagnostics"]["primary_cost_cap"])
        self.assertFalse(mip["diagnostics"]["degraded"], mip["diagnostics"])
        self.assertEqual(mip["diagnostics"]["primary_cost_cap"], lp["diagnostics"]["primary_cost_cap"])
        self.assertAlmostEqual(mip["diagnostics"]["primary_optimum"], -181., places=6)
        self.assertLessEqual(abs(np.sum(mip["c"]+mip["b"])-np.sum(lp["c"]+lp["b"])), 1e-5)
        for stage in ("primary", "secondary"):
            self.assertTrue(mip["diagnostics"][stage]["certificate"]["passed"])
        json.dumps(mip["diagnostics"], allow_nan=False)

    def test_milp_primary_bound_failure_is_not_proven(self):
        original = certificate.milp

        def corrupt(*args, **kwargs):
            result = original(*args, **kwargs)
            result.mip_dual_bound = result.fun-10.
            result.mip_gap = 1.
            return result

        with patch.object(certificate, "milp", side_effect=corrupt):
            result = certificate.solve_milp([100.], [0.], [2.], 6000., SEED, terminal_energy=6000.)
        self.assertFalse(result["diagnostics"]["primary"]["certificate"]["passed"])
        self.assertFalse(result["diagnostics"]["result_usable"])

    def test_supplied_cost_cap_cannot_relax_approved_selection_budget(self):
        for method in ("lp", "milp"):
            with self.subTest(method=method):
                result = planner.plan_day([100.], [0.], [2.], 6000., SEED,
                                          terminal_energy=6000., method=method, primary_cost_cap=210.)
                self.assertFalse(result["diagnostics"]["result_usable"])
                self.assertIn("PRIMARY_COST_CAP_EXCEEDS_APPROVED_TOLERANCE",
                              result["diagnostics"]["degraded_reasons"])

    def test_milp_feasible_secondary_timeout_and_exhausted_budget(self):
        original = certificate.milp
        options = []

        def stop_second(*args, **kwargs):
            options.append(kwargs["options"].copy())
            result = original(*args, **kwargs)
            if len(options) == 2:
                result.status, result.success = 1, False
                result.message = "constructed secondary timeout"
            return result

        with patch.object(certificate, "milp", side_effect=stop_second):
            result = certificate.solve_milp([100.], [0.], [2.], 6000., SEED, terminal_energy=6000.)
        self.assertEqual(result["diagnostics"]["policy_status"], "SECONDARY_OPTIMUM_NOT_PROVEN")
        self.assertTrue(result["diagnostics"]["result_usable"])
        self.assertTrue(all(item["random_seed"] == SEED and item["threads"] == 1 for item in options))
        self.assertGreater(options[0]["time_limit"], options[1]["time_limit"])
        with patch.object(certificate, "milp") as solve:
            result = certificate.solve_milp([100.], [0.], [2.], 6000., SEED,
                                           terminal_energy=6000., budget_seconds=0.)
        solve.assert_not_called()
        self.assertFalse(result["diagnostics"]["result_usable"])


if __name__ == "__main__":
    unittest.main()

"""Hand-checkable constructed fixtures, not official data or competition results."""

import json
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.microgrid.physics import (ENERGY_TOLERANCE_KWH, SLOT_ENERGY_LIMIT_KWH,
                                   emergency_events, replay_day)


class ReplayPhysicalTests(unittest.TestCase):
    def assertPhysical(self, result):
        self.assertTrue(result["metrics"]["constraints_passed"], result["metrics"]["constraint_violations"])
        json.dumps(result["metrics"], allow_nan=False)

    def test_no_storage_bills_all_committed_energy_and_preserves_actual_initial_state(self):
        result = replay_day([100, 100], [30, 20], [2, 3], [80, 10],
                            [5000, 5500, 4500], 5000, False)
        np.testing.assert_array_equal(result["energy"], [5000, 5000, 5000])
        np.testing.assert_array_equal(result["c"], [0, 0])
        np.testing.assert_array_equal(result["b"], [0, 0])
        np.testing.assert_array_equal(result["w"], [10, 0])
        np.testing.assert_array_equal(result["u"], [0, 70])
        self.assertEqual(result["metrics"]["ordinary_cost"], 190)
        self.assertEqual(result["metrics"]["emergency_cost"], 1050)
        self.assertEqual(result["metrics"]["actualcost"], 1240)
        self.assertPhysical(result)

    def test_single_round_trip_has_bus_100_to_81_and_internal_90_each_way(self):
        result = replay_day([0, 81], [0, 0], [1, 1], [100, 0],
                            [6000, 6090, 6000], 6000, True)
        np.testing.assert_allclose(result["c"], [100, 0], atol=1e-12)
        np.testing.assert_allclose(result["b"], [0, 81], atol=1e-12)
        np.testing.assert_allclose(result["energy"], [6000, 6090, 6000], atol=1e-12)
        np.testing.assert_allclose(result["u"], [0, 0], atol=1e-12)
        self.assertAlmostEqual(result["metrics"]["conversion_loss_kwh"], 19)
        self.assertPhysical(result)

    def test_equal_target_retains_inventory_instead_of_greedy_discharge(self):
        result = replay_day([100, 0], [0, 100], [1, 1], [0, 0],
                            [6000, 6000, 6000], 6000, True)
        np.testing.assert_array_equal(result["b"], [0, 0])
        np.testing.assert_array_equal(result["c"], [0, 0])
        np.testing.assert_array_equal(result["u"], [100, 0])
        np.testing.assert_array_equal(result["w"], [0, 100])
        self.assertPhysical(result)

    def test_feedback_uses_end_boundary_target_and_only_charges_available_surplus(self):
        result = replay_day([0], [20], [1], [0], [5500, 6090], 6000, True)
        self.assertEqual(result["c"][0], 20)
        self.assertEqual(result["energy"][1], 6018)
        self.assertEqual(result["u"][0], 0)
        self.assertEqual(result["metrics"]["terminal_target_error_kwh"], -72)
        self.assertPhysical(result)

    def test_soc_upper_boundary_limits_bus_charge_with_efficiency(self):
        result = replay_day([0], [1000], [1], [0], [10750, 10800], 10750, True)
        self.assertAlmostEqual(result["c"][0], 50 / 0.9)
        self.assertAlmostEqual(result["energy"][1], 10800)
        self.assertAlmostEqual(result["w"][0], 1000 - 50 / 0.9)
        self.assertPhysical(result)

    def test_soc_lower_boundary_limits_bus_discharge_with_efficiency(self):
        result = replay_day([1000], [0], [1], [0], [1250, 1200], 1250, True)
        self.assertEqual(result["b"][0], 45)
        self.assertEqual(result["u"][0], 955)
        self.assertEqual(result["energy"][1], 1200)
        self.assertPhysical(result)

    def test_bus_power_bound_is_5000_divided_by_six_in_both_directions(self):
        charge = replay_day([0], [2000], [1], [0], [6000, 10800], 6000, True)
        discharge = replay_day([2000], [0], [1], [0], [6000, 1200], 6000, True)
        self.assertEqual(charge["c"][0], SLOT_ENERGY_LIMIT_KWH)
        self.assertEqual(discharge["b"][0], SLOT_ENERGY_LIMIT_KWH)
        self.assertAlmostEqual(charge["energy"][1], 6750)
        self.assertAlmostEqual(discharge["energy"][1], 6000 - (5000 / 6) / 0.9)
        self.assertAlmostEqual(charge["metrics"]["max_charge_power_kw"], 5000)
        self.assertAlmostEqual(discharge["metrics"]["max_discharge_power_kw"], 5000)
        self.assertPhysical(charge)
        self.assertPhysical(discharge)

    def test_emergency_never_charges_battery_even_with_higher_target(self):
        result = replay_day([100], [0], [2], [20], [6000, 7000], 6000, True)
        self.assertEqual(result["c"][0], 0)
        self.assertEqual(result["b"][0], 0)
        self.assertEqual(result["u"][0], 80)
        self.assertEqual(result["energy"][1], 6000)
        self.assertPhysical(result)

    def test_final_ten_minute_slot_uses_145th_boundary_and_is_not_dropped(self):
        g = np.zeros(144)
        g[-1] = 100
        targets = np.full(145, 6000.0)
        targets[-1] = 6090
        result = replay_day(np.zeros(144), np.zeros(144), np.ones(144),
                            g, targets, 6000, True)
        self.assertEqual(result["c"][-1], 100)
        self.assertEqual(result["energy"][-1], 6090)
        self.assertEqual(len(result["energy"]), 145)
        self.assertEqual(result["metrics"]["ordinary_energy_kwh"], 100)
        self.assertPhysical(result)

    def test_later_truth_changes_do_not_change_earlier_feedback(self):
        first = replay_day([0, 81, 0], [0, 0, 0], [1, 1, 1], [100, 0, 0],
                           [6000, 6090, 6000, 6000], 6000, True)
        second = replay_day([0, 81, 900], [0, 0, 100], [1, 1, 10], [100, 0, 0],
                            [6000, 6090, 6000, 6000], 6000, True)
        for key in ("g", "c", "b", "u", "w"):
            np.testing.assert_array_equal(first[key][:2], second[key][:2])
        np.testing.assert_array_equal(first["energy"][:3], second["energy"][:3])
        self.assertPhysical(second)

    def test_settlement_prices_only_change_cost_not_actions(self):
        arguments = dict(load_kwh=[100, 81], pv_kwh=[0, 0], ordinary_g=[200, 0],
                         target_energy=[6000, 6090, 6000], initial_energy=6000,
                         storage_enabled=True)
        first = replay_day(prices=[1, 2], **arguments)
        second = replay_day(prices=[9, 7], **arguments)
        for key in ("g", "c", "b", "u", "w", "energy"):
            np.testing.assert_array_equal(first[key], second[key])
        self.assertNotEqual(first["metrics"]["total_cost"], second["metrics"]["total_cost"])

    def test_inputs_are_unchanged_and_returned_arrays_do_not_alias(self):
        load = np.array([0.0])
        g = np.array([100.0])
        targets = np.array([6000.0, 6090.0])
        result = replay_day(load, [0], [1], g, targets, 6000, True)
        np.testing.assert_array_equal(g, [100])
        np.testing.assert_array_equal(targets, [6000, 6090])
        result["g"][0] = 5
        result["target_energy"][0] = 7
        np.testing.assert_array_equal(g, [100])
        np.testing.assert_array_equal(targets, [6000, 6090])

    def test_cross_day_execution_uses_actual_not_previous_target(self):
        first = replay_day([0], [20], [1], [0], [6000, 7000], 6000, True)
        second = replay_day([18], [0], [1], [0], [7000, 6000],
                            first["energy"][-1], True)
        self.assertEqual(second["energy"][0], 6018)
        self.assertAlmostEqual(second["b"][0], 16.2)
        self.assertAlmostEqual(second["u"][0], 1.8)
        self.assertAlmostEqual(second["energy"][1], 6000)
        self.assertPhysical(second)

    def test_invalid_shapes_nonfinite_values_negative_flows_and_prices_fail(self):
        good = dict(load_kwh=[1], pv_kwh=[0], prices=[1], ordinary_g=[1],
                    target_energy=[6000, 6000], initial_energy=6000, storage_enabled=True)
        invalid = [
            ("load_kwh", []), ("load_kwh", [[1]]), ("load_kwh", [-1]),
            ("pv_kwh", [-1]), ("ordinary_g", [-1e-9]),
            ("prices", [0]), ("prices", [-1]), ("prices", [float("nan")]),
            ("load_kwh", [float("inf")]), ("target_energy", [6000]),
            ("target_energy", [6000, 11000]), ("pv_kwh", [0, 0]),
            ("initial_energy", 1199), ("initial_energy", float("nan")),
        ]
        for key, value in invalid:
            with self.subTest(key=key, value=value):
                with self.assertRaises(ValueError):
                    replay_day(**(good | {key: value}))
        with self.assertRaises(TypeError):
            replay_day(**(good | {"storage_enabled": "false"}))


class EmergencyEventTests(unittest.TestCase):
    def test_adjacent_events_first_last_and_threshold_reconciliation(self):
        eps = ENERGY_TOLERANCE_KWH
        u = [2, 3, 0, eps, 4, eps / 2, 5]
        report = emergency_events(u)
        self.assertEqual(report["events"], [
            {"slot_start": 0, "slot_end_exclusive": 2, "energy": 5.0},
            {"slot_start": 4, "slot_end_exclusive": 5, "energy": 4.0},
            {"slot_start": 6, "slot_end_exclusive": 7, "energy": 5.0},
        ])
        self.assertAlmostEqual(report["subthreshold_energy_kwh"], eps * 1.5)
        self.assertEqual(report["subthreshold_positive_slot_count"], 2)
        self.assertLessEqual(report["reconciliation_residual_kwh"], 1e-12)
        json.dumps(report, allow_nan=False)

    def test_no_event_and_day_boundary_remain_separate(self):
        self.assertEqual(emergency_events([0, 0])["events"], [])
        day_one = emergency_events([0, 2])
        day_two = emergency_events([3, 0])
        self.assertEqual(day_one["events"][0]["slot_start"], 1)
        self.assertEqual(day_two["events"][0]["slot_start"], 0)
        self.assertEqual(day_one["reported_event_energy_kwh"], 2)
        self.assertEqual(day_two["reported_event_energy_kwh"], 3)

    def test_threshold_energy_is_billed_and_not_discarded_in_physics(self):
        eps = ENERGY_TOLERANCE_KWH
        result = replay_day([eps, eps / 2], [0, 0], [2, 4], [0, 0],
                            [6000, 6000, 6000], 6000, False)
        self.assertEqual(result["metrics"]["emergency_reported_slot_count"], 0)
        self.assertEqual(result["metrics"]["emergency_positive_slot_count"], 2)
        self.assertAlmostEqual(result["metrics"]["emergency_cost"], 20 * eps)
        self.assertAlmostEqual(result["metrics"]["subthreshold_emergency_energy_kwh"], 1.5 * eps)

    def test_invalid_emergency_energy_fails(self):
        for u in ([-1], [float("inf")], []):
            with self.subTest(u=u):
                with self.assertRaises(ValueError):
                    emergency_events(u)


if __name__ == "__main__":
    unittest.main()

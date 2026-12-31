"""Small, deterministic cases that run without contest files."""

import unittest

import numpy as np

from src.microgrid.physics import replay_day
from src.microgrid.q1_cycle import solve_primary_day, to_physical_day, to_template_order
from src.microgrid.q3_ledger import audit_versions
from src.microgrid.q4_price import forecast_completed_same_slot


class DispatchTests(unittest.TestCase):
    def test_midnight_is_last_in_template_and_first_in_physical_day(self):
        rows = np.arange(1, 145)
        day = to_physical_day(rows)
        self.assertEqual(day[0], 144)
        np.testing.assert_array_equal(day[1:], rows[:-1])
        np.testing.assert_array_equal(to_template_order(day), rows)

    def test_cyclic_optimizer_moves_purchase_to_cheaper_slot(self):
        # Buying 100 kWh in slot one delivers 81 kWh after both 90% efficiencies.
        plan = solve_primary_day(
            load=np.array([0.0, 81.0]),
            pv=np.zeros(2),
            price=np.array([1.0, 2.0]),
            seed=42,
        )
        np.testing.assert_allclose(plan["g"], [100, 0], atol=1e-6)
        np.testing.assert_allclose(plan["energy"], [6000, 6090, 6000], atol=1e-6)
        self.assertAlmostEqual(plan["diagnostics"]["primary_optimum_yuan"], 100)

    def test_cplus_stores_unexpected_surplus_before_emergency_purchase(self):
        # A 100 kWh solar surplus can cover 81 of the next 82 kWh.
        result = replay_day(
            load_kwh=[0, 82],
            pv_kwh=[100, 0],
            prices=[1, 2],
            ordinary_g=[0, 0],
            target_energy=[6000, 6000, 6000],
            initial_energy=6000,
            storage_enabled=True,
            feedback_rule="cplus",
        )
        np.testing.assert_allclose(result["energy"], [6000, 6090, 6000])
        np.testing.assert_allclose(result["u"], [0, 1])
        self.assertAlmostEqual(result["metrics"]["total_cost"], 10)
        self.assertTrue(result["metrics"]["constraints_passed"])


def version(clock, purchases):
    timestamp = f"2025-01-01T{clock}:00"
    return dict(issued_at=timestamp, input_cutoff=timestamp,
                forecast_issued_at=timestamp, q=purchases)


class SettlementTests(unittest.TestCase):
    starts = ["2025-01-01T00:10:00", "2025-01-01T00:20:00"]

    def test_cancel_then_restore_still_costs_two_revision_fees(self):
        versions = [
            version("00:00", [1, 3]),
            version("00:10", [1, 2]),
            version("00:20", [1, 3]),
        ]
        bill = audit_versions([1, 2], self.starts, versions, [0, 0])
        # Base cost 7. Cancelling refunds 2 less a penalty of 1. Restoring costs 3.
        self.assertAlmostEqual(bill["net_adjustment_cost_yuan"], 2)
        self.assertAlmostEqual(bill["total_cost_yuan"], 9)

    def test_revision_cannot_change_a_delivered_slot(self):
        versions = [version("00:00", [1, 3]), version("00:20", [0, 3])]
        with self.assertRaisesRegex(ValueError, "delivered slot"):
            audit_versions([1, 2], self.starts, versions, [0, 0])

    def test_price_forecast_uses_last_seven_days_at_each_slot(self):
        slots = np.arange(144, dtype=float)
        days = np.arange(1, 9, dtype=float)
        history = days[:, None] + slots
        history[0] = 10000  # This outlier falls outside the window.
        prices, metadata = forecast_completed_same_slot(history)
        np.testing.assert_allclose(prices, slots + 5)
        self.assertEqual(metadata["window_days"], 7)


if __name__ == "__main__":
    unittest.main()

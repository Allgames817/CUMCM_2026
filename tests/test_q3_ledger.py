"""Hand-computable synthetic accounting fixtures, not competition results."""
import unittest
import numpy as np
from src.microgrid.q3_ledger import audit_versions


def version(hour, q, **changes):
    stamp = f"2025-03-20T{hour:02d}:00:00"
    return dict(issued_at=stamp, input_cutoff=stamp,
                forecast_issued_at=stamp, q=q, **changes)


class VersionLedgerTests(unittest.TestCase):
    def test_path_100_120_90_is_not_net_delta_settlement(self):
        report = audit_versions([2.], ["2025-03-20T19:00:00"],
                                [version(0, [100]), version(6, [120]),
                                 version(12, [90])], [3])
        self.assertEqual(report["original_plan_cost_yuan"], 200)
        self.assertEqual(report["refund_yuan"], -60)
        self.assertEqual(report["breach_penalty_yuan"], 30)
        self.assertEqual(report["upward_adjustment_cost_yuan"], 60)
        self.assertEqual(report["ordinary_settlement_yuan"], 230)
        self.assertEqual(report["total_cost_yuan"], 260)
        self.assertEqual(report["max_adjustments_per_slot"], 2)
        self.assertNotEqual(report["ordinary_settlement_yuan"], 190)

    def test_three_revisions_of_future_slot_and_delivery_boundary(self):
        records = [version(0, [10, 100]), version(6, [20, 120]),
                   version(12, [20, 90]), version(18, [20, 110])]
        report = audit_versions([1, 2], ["2025-03-20T06:00:00",
                                       "2025-03-20T18:00:00"], records, [0, 0])
        self.assertEqual(report["max_adjustments_per_slot"], 3)
        self.assertEqual(report["ordinary_settlement_yuan"], 315)

    def test_delivered_slot_cannot_be_revised_even_by_roundoff(self):
        for value in (11, 10+1e-10):
            with self.assertRaisesRegex(ValueError, "delivered"):
                audit_versions([1], ["2025-03-20T06:00:00"],
                               [version(0, [10]), version(12, [value])], [0])

    def test_future_forecast_and_actual_cutoff_rejected(self):
        for field in ("forecast_issued_at", "input_cutoff"):
            late = version(6, [12])
            late[field] = "2025-03-20T12:00:00"
            with self.assertRaisesRegex(ValueError, "Future"):
                audit_versions([1], ["2025-03-20T19:00:00"],
                               [version(0, [10]), late], [0])

    def test_no_updates_and_planning_row_tail(self):
        records = [version(0, [10]), version(18, [9])]
        report = audit_versions([2], ["2025-03-21T00:00:00"], records, [0])
        self.assertEqual(report["ordinary_settlement_yuan"], 19)
        baseline = audit_versions([2], ["2025-03-21T00:00:00"], records[:1], [0])
        self.assertEqual(baseline["revision_events"], 0)

    def test_malformed_ledger_rejected(self):
        for records in ([], [version(0, [10]), version(0, [12])],
                        [version(0, [10]), version(6, [12, 13])],
                        [version(0, [np.nan])]):
            with self.assertRaises(ValueError):
                audit_versions([1], ["2025-03-20T19:00:00"], records, [0])


if __name__ == "__main__":
    unittest.main()

import unittest
from unittest.mock import patch
import numpy as np
from src.microgrid.policy import interpolate_hourly, midnight_plan
from src.microgrid.data import numeric
from src.cumcm_data_audit import validate_endpoints, slot_interval
from datetime import date


class PolicyTests(unittest.TestCase):
    def test_constant_hourly_integral(self):
        np.testing.assert_allclose(interpolate_hourly(np.full(24, 600.), 600.), 100.)

    def test_linear_ramp_and_end(self):
        value = interpolate_hourly(np.arange(1, 25) * 600., 0.)
        self.assertAlmostEqual(value[0], 600 / 72)
        self.assertAlmostEqual(value.sum(), .5 * 24 * 14400)
        self.assertAlmostEqual(value[-1], ((23 + 5 / 6) * 600 + 14400) / 12)

    def test_history_window_and_no_storage(self):
        hist = np.arange(1, 10)[:, None] * np.ones((9, 144))
        out = midnight_plan("Q2", hist, hist * 0, hist * 0 + 1, None, None, 6000, np.ones(144), 1)
        np.testing.assert_allclose(out["g"], 6.)  # days 3..9 only
        self.assertEqual(out["diagnostics"]["history_days"], 7)
        np.testing.assert_array_equal(out["energy"], np.full(145, 6000))

    def test_cold_start_cannot_use_current_truth(self):
        q2 = midnight_plan("Q2", [], [], [], None, None, 6000, np.ones(144), 1)
        self.assertEqual(q2["g"].sum(), 0.)
        self.assertEqual(q2["diagnostics"]["status"], "NO_HISTORY_POLICY_SENTINEL")
        out = midnight_plan("Q4.3", [], [], [], np.ones(24) * 12., None, 6000, np.ones(144), 1)
        np.testing.assert_array_equal(out["load_hat"], 0.)
        self.assertTrue(out["diagnostics"].get("used_issued_s3"))
        self.assertNotEqual(out["diagnostics"].get("status"), "NO_HISTORY_POLICY_SENTINEL")
        np.testing.assert_array_equal(out["pv_hat"], 2.)

    def test_planner_only_receives_past_and_current_release(self):
        hist = np.ones((2, 144)) * 3
        with patch("src.microgrid.policy.plan_day", return_value={"g": np.ones(144), "energy": np.ones(145)*6000, "diagnostics": {}}) as mock:
            midnight_plan("Q4.3", hist, hist * 0, hist * 2, np.ones(24) * 12, 12, 7000, np.ones(144) * 999, 20260910)
            load, pv, price, energy, seed = mock.call_args.args
            np.testing.assert_array_equal(load, np.ones(144)*3)
            np.testing.assert_array_equal(pv, np.ones(144)*2)
            np.testing.assert_array_equal(price, np.ones(144)*6)
            self.assertEqual((energy, seed), (7000, 20260910))

    def test_time_boundaries(self):
        labels = [f"{(k*10)//60}:{(k*10)%60:02}" for k in range(1, 144)] + ["0:00+1"]
        self.assertEqual(validate_endpoints(labels)[-1], 1440)
        start, end = slot_interval(date(2025, 12, 31), 144)
        self.assertEqual(start.isoformat(), "2025-12-31T23:50:00")
        self.assertEqual(end.isoformat(), "2026-01-01T00:00:00")

    def test_no_silent_cleaning(self):
        for bad in ([None], ["0"], [-1], [np.nan], [True]):
            with self.assertRaises(ValueError):
                numeric(bad, "toy")
        with self.assertRaises(ValueError):
            numeric([0], "price", positive=True)


if __name__ == "__main__":
    unittest.main()

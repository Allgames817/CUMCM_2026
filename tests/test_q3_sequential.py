"""Controller regression tests; synthetic fixtures are not competition evidence."""
import unittest
from datetime import date, timedelta
import numpy as np
from src.microgrid.q3_sequential import Forecasts
from src.microgrid.planner import plan_day


class SequentialTests(unittest.TestCase):
    def fixture(self):
        return {"load": np.full((365, 144), 500.), "pv": np.full((365, 144), 100.),
                "forecast_hourly_kw": np.full((365, 4, 24), 600.),
                "dates": np.array([str(date(2025, 1, 1)+timedelta(days=i)) for i in range(365)]),
                "fixed_prices": np.ones(144)}

    def test_mixed_objective_next_day_normal_price(self):
        result = plan_day(np.array([0., 100.]), np.zeros(2), np.array([1., 3.]),
                          1200., 20260911, previous_g=np.array([0.]))
        self.assertFalse(result["diagnostics"]["degraded"])
        self.assertAlmostEqual(result["diagnostics"]["primary_optimum"], 150/.81, places=6)

    def test_mixed_objective_cancellation_receives_refund(self):
        result = plan_day(np.zeros(2), np.zeros(2), np.array([2., 3.]),
                          1200., 20260911, previous_g=np.array([100.]))
        self.assertAlmostEqual(result["diagnostics"]["primary_optimum"], -100., places=6)

    def test_future_actual_and_future_issued_forecasts_do_not_change_decision(self):
        for day, hour in ((0, 0), (31, 0), (171, 12), (364, 18)):
            src = self.fixture()
            original = Forecasts(src).decision(day, hour)
            issue = day*144+hour*6
            for key in ("load", "pv"):
                src[key].reshape(-1)[max(0, issue-1):] += 10000
            src["forecast_hourly_kw"][day, hour//6+1:] += 9999
            src["forecast_hourly_kw"][day+1:] += 9999
            changed = Forecasts(src).decision(day, hour)
            for key in ("load", "pv", "margin"):
                np.testing.assert_array_equal(original[key], changed[key])
            for values in (original, changed):
                net = values["load"]-values["pv"]+values["margin"]
                values["plan"] = plan_day(np.maximum(net, 0), np.maximum(-net, 0),
                                          np.ones(len(net)), 4500., 20260911)["g"]
            np.testing.assert_array_equal(original["plan"], changed["plan"])

    def test_exact_integration_and_f24_transition(self):
        src = self.fixture()
        src["forecast_hourly_kw"][10, 0] = np.arange(1, 25)*60.
        exact = Forecasts(src).point(10, 0)
        left = Forecasts(src, integration="start").point(10, 0)
        # 01:00--01:10 on slope 60 kW/h, integral exceeds start approximation by 5/6 kWh.
        pos = np.flatnonzero(exact["ticks"] == 10*144+6)[0]
        self.assertAlmostEqual(exact["pv"][pos]-left["pv"][pos], 5/6)
        pos24 = np.flatnonzero(exact["ticks"] == 11*144)[0]
        self.assertEqual(left["pv"][pos24], 1440/6)
        self.assertAlmostEqual(exact["pv"][pos24], (1440+1300)/12)

    def test_midnight_excludes_unfinished_previous_planning_row(self):
        src = self.fixture()
        before = Forecasts(src).decision(31, 0)
        src["load"][30] += 1e6
        after = Forecasts(src).decision(31, 0)
        np.testing.assert_array_equal(before["load"], after["load"])

    def test_frozen_purchase_and_forecast_emergency(self):
        # One frozen slot, empty battery: ê must cover the whole net load.
        mask = np.array([False])
        result = plan_day(np.array([100.]), np.zeros(1), np.array([2.]),
                          1200., 20260911, previous_g=np.array([0.]),
                          editable_mask=mask, forecast_emergency=True)
        self.assertFalse(result["diagnostics"]["degraded"], result["diagnostics"])
        self.assertAlmostEqual(result["g"][0], 0.0, places=6)
        self.assertGreaterEqual(result["e_hat"][0], 100.-1e-6)
        held = plan_day(np.array([0., 80.]), np.zeros(2), np.array([1., 1.]),
                        1200., 20260911, previous_g=np.array([10., 50.]),
                        editable_mask=np.array([True, False]), forecast_emergency=True)
        self.assertAlmostEqual(held["g"][1], 50.0, places=6)
        self.assertLessEqual(held["e_hat"][0], 1e-6)

    def test_six_hour_mask_is_36_slots(self):
        from src.microgrid.q3_sequential import six_hour_mask
        for hour, remaining in ((6, 109), (12, 73), (18, 37)):
            editable, end = six_hour_mask(hour, remaining)
            self.assertEqual(int(editable.sum()), 36)
            self.assertEqual(end- {6: 35, 12: 71, 18: 107}[hour], 36)
            self.assertFalse(editable[-1])

    def test_evening_flag_does_not_change_morning_or_noon(self):
        src = self.fixture()
        for hour in (6, 12):
            plain = Forecasts(src).decision(35, hour)
            corrected = Forecasts(src, evening_load_correct=True).decision(35, hour)
            for key in ("load", "pv", "margin"):
                np.testing.assert_array_equal(plain[key], corrected[key])
            self.assertNotIn("evening_load_correct", corrected["metadata"])

    def test_evening_correction_uses_afternoon_actual_only(self):
        src = self.fixture()
        day = 35
        plain = Forecasts(src).decision(day, 18)
        on = Forecasts(src, evening_load_correct=True)
        original = on.decision(day, 18)
        ticks = original["ticks"]
        rows = (ticks - 1) // 144
        slots = (ticks - 1) % 144
        same_evening = (rows == day) & (slots >= 107)
        later_row = rows != day
        np.testing.assert_array_equal(plain["pv"], original["pv"])
        np.testing.assert_array_equal(plain["load"][later_row], original["load"][later_row])
        np.testing.assert_allclose(plain["load"][same_evening], original["load"][same_evening], atol=1e-12)
        self.assertTrue(original["metadata"]["evening_load_correct"])
        self.assertAlmostEqual(original["metadata"]["evening_bias_kwh"], 0.0, places=8)

        src["load"][day, 71:107] += 12.5
        after_afternoon = Forecasts(src, evening_load_correct=True).decision(day, 18)
        np.testing.assert_allclose(after_afternoon["load"][same_evening], original["load"][same_evening] + 12.5)
        np.testing.assert_array_equal(after_afternoon["load"][later_row], original["load"][later_row])
        np.testing.assert_array_equal(after_afternoon["pv"], original["pv"])
        self.assertAlmostEqual(after_afternoon["metadata"]["evening_bias_kwh"], 12.5, places=8)

        src["load"][day, 107:] += 99
        src["load"][day + 1] += 80
        after_future = Forecasts(src, evening_load_correct=True).decision(day, 18)
        np.testing.assert_array_equal(after_future["load"], after_afternoon["load"])
        np.testing.assert_array_equal(after_future["pv"], after_afternoon["pv"])
        np.testing.assert_array_equal(after_future["margin"], after_afternoon["margin"])

    def test_parse_hours_freezes_unique_subset(self):
        from src.microgrid.q3_sequential import parse_hours
        self.assertEqual(parse_hours("6,18,12"), (6, 12, 18))
        self.assertIsNone(parse_hours(""))
        with self.assertRaises(ValueError):
            parse_hours("6,12,18,6")
        with self.assertRaises(ValueError):
            parse_hours("8")

    def varied(self):
        src = self.fixture()
        rng = np.random.default_rng(20260911)
        src["load"] = 350 + 120 * rng.random((365, 144))
        src["pv"] = 10 + 50 * rng.random((365, 144))
        return src

    def test_rcal_requires_load_correction(self):
        with self.assertRaises(ValueError):
            Forecasts(self.fixture(), evening_residual_recalibrate=True)

    def test_l18_without_rcal_keeps_uncorrected_margin(self):
        src = self.varied()
        main = Forecasts(src).decision(40, 18)
        l18 = Forecasts(src, evening_load_correct=True).decision(40, 18)
        np.testing.assert_array_equal(main["margin"], l18["margin"])
        np.testing.assert_array_equal(main["pv"], l18["pv"])
        self.assertEqual(l18["risk_metadata"]["residual_source"], "uncorrected_point")
        self.assertNotIn("evening_residual_recalibrate", l18["metadata"])

    def test_rcal_matches_l18_points_and_may_change_margin(self):
        src = self.varied()
        l18 = Forecasts(src, evening_load_correct=True).decision(40, 18)
        rcal = Forecasts(src, evening_load_correct=True,
                         evening_residual_recalibrate=True).decision(40, 18)
        np.testing.assert_allclose(l18["load"], rcal["load"], atol=1e-12)
        np.testing.assert_array_equal(l18["pv"], rcal["pv"])
        self.assertEqual(rcal["risk_metadata"]["residual_source"], "corrected_evening_load")
        self.assertTrue(rcal["metadata"]["evening_residual_recalibrate"])
        self.assertTrue(np.any(np.abs(l18["margin"] - rcal["margin"]) > 1e-12))

    def test_rcal_does_not_change_morning_or_noon(self):
        src = self.varied()
        for hour in (6, 12):
            plain = Forecasts(src).decision(40, hour)
            rcal = Forecasts(src, evening_load_correct=True,
                             evening_residual_recalibrate=True).decision(40, hour)
            for key in ("load", "pv", "margin"):
                np.testing.assert_array_equal(plain[key], rcal[key])

    def test_rcal_causal_future_does_not_change_decision(self):
        src = self.varied()
        day, hour = 40, 18
        original = Forecasts(src, evening_load_correct=True,
                             evening_residual_recalibrate=True).decision(day, hour)
        issue = day * 144 + hour * 6
        src["load"].reshape(-1)[issue:] += 50
        src["pv"].reshape(-1)[issue:] += 30
        src["forecast_hourly_kw"][day, hour // 6 + 1:] += 999
        src["forecast_hourly_kw"][day + 1:] += 999
        after = Forecasts(src, evening_load_correct=True,
                          evening_residual_recalibrate=True).decision(day, hour)
        for key in ("load", "pv", "margin"):
            np.testing.assert_array_equal(original[key], after[key])
        if after["risk_metadata"]["latest_error_end"] is not None:
            self.assertLessEqual(after["risk_metadata"]["latest_error_end"],
                                 after["metadata"]["issued_at"])

    def test_rcal_uses_historical_bias_not_today(self):
        src = self.varied()
        day = 40
        past_day = 37
        before = Forecasts(src, evening_load_correct=True,
                           evening_residual_recalibrate=True)
        past_uncorr = before.point(past_day, 18)
        past_corr = before.corrected_point(past_day, 18)
        today = before.decision(day, 18)
        ticks = today["ticks"]
        same_evening = ((ticks - 1) // 144 == day) & ((ticks - 1) % 144 >= 107)
        src["load"][day, 71:107] += 25
        after_today = Forecasts(src, evening_load_correct=True,
                                evening_residual_recalibrate=True).decision(day, 18)
        np.testing.assert_allclose(after_today["load"][same_evening], today["load"][same_evening] + 25, atol=1e-12)
        np.testing.assert_array_equal(after_today["load"][~same_evening], today["load"][~same_evening])
        src["load"][past_day, 71:107] += 40
        mutated = Forecasts(src, evening_load_correct=True,
                            evening_residual_recalibrate=True)
        past_uncorr_after = mutated.point(past_day, 18)
        past_corr_after = mutated.corrected_point(past_day, 18)
        past_mask = ((past_corr["ticks"] - 1) // 144 == past_day) & ((past_corr["ticks"] - 1) % 144 >= 107)
        np.testing.assert_array_equal(past_uncorr_after["load"], past_uncorr["load"])
        np.testing.assert_allclose(
            past_corr_after["load"][past_mask], past_corr["load"][past_mask] + 40, atol=1e-12,
        )
        self.assertAlmostEqual(
            past_corr_after["metadata"]["evening_bias_kwh"] - past_corr["metadata"]["evening_bias_kwh"],
            40.0, places=8,
        )
        today_bias = after_today["metadata"]["evening_bias_kwh"]
        self.assertNotAlmostEqual(today_bias, past_corr_after["metadata"]["evening_bias_kwh"])


if __name__ == "__main__":
    unittest.main()

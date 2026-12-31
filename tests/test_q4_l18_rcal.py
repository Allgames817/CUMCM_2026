"""Q4.3 L18-RCAL transfer tests. Synthetic fixtures are not competition evidence."""
from __future__ import annotations

from contextlib import redirect_stderr
from io import StringIO
import tempfile
import unittest
from argparse import Namespace
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from src.microgrid.q3_sequential import Forecasts, run_policy
from src.microgrid.q4_3_sequential import (
    evening_flags,
    parse_args,
    resolve_inherited,
    resolve_model_id,
)
from src.microgrid.q4_price import CAUSAL_S4_MEAN7, freeze_day_price_hat, ticks_planning_prices


SEED = 20260911


def fixture(days=45):
    rng = np.random.default_rng(SEED)
    slots = np.arange(144)
    load = np.vstack([
        420.0 + 80.0 * np.sin(2 * np.pi * slots / 144) + 25.0 * ((day % 7) - 3)
        + 12.0 * rng.random(144)
        for day in range(days)
    ])
    pv = np.vstack([
        np.maximum(0.0, 90.0 * np.sin(np.pi * (slots - 24) / 96) * (1 + 0.02 * (day % 5)))
        for day in range(days)
    ])
    prices = np.vstack([
        0.35 + 0.15 * ((slots >= 48) & (slots < 126)) + 0.02 * (day % 9)
        for day in range(days)
    ])
    src = {
        "load": load,
        "pv": pv,
        "forecast_hourly_kw": np.full((days, 4, 24), 540.0),
        "dates": np.array([
            str(date(2025, 1, 1) + timedelta(days=i)) for i in range(days)
        ]),
        "fixed_prices": np.where((slots >= 48) & (slots < 126), 1.0, 0.4).astype(float),
        "prices": prices,
    }
    src["forecast_hourly_kw"][:, 1] = 720.0
    src["forecast_hourly_kw"][:, 2] = 360.0
    src["forecast_hourly_kw"][:, 3] = 180.0
    return src


class Q43L18RcalTests(unittest.TestCase):
    def test_cli_defaults_keep_old_q43_off(self):
        parsed = parse_args([
            "--inputs", "outputs/inputs/inputs.npz",
            "--output-dir", "tmp-q43-default",
            "--hours", "6,12",
        ])
        self.assertFalse(parsed.evening_load_correct)
        self.assertFalse(parsed.evening_residual_recalibrate)
        self.assertEqual(parsed.price_mode, CAUSAL_S4_MEAN7)
        self.assertEqual(parsed.alpha, 0.8)
        self.assertEqual(parsed.hours, "6,12")
        self.assertEqual(resolve_model_id(parsed.mode, False, False), "Q43-M6H")
        self.assertEqual(evening_flags(Namespace(hours="6,12")), (False, False))

    def test_rcal_requires_load_correct_and_frozen_hours(self):
        base = [
            "--inputs", "x.npz", "--output-dir", "tmp",
            "--mode", "main", "--hours", "6,12,18",
        ]
        with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
            parse_args(base + ["--evening-residual-recalibrate"])
        with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
            parse_args(base[:-1] + ["6,12", "--evening-load-correct"])
        with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
            parse_args(base + ["--evening-load-correct", "--select-on-january", "--days", "31"])
        parsed = parse_args(base + ["--evening-load-correct", "--evening-residual-recalibrate"])
        self.assertTrue(parsed.evening_load_correct)
        self.assertTrue(parsed.evening_residual_recalibrate)
        self.assertEqual(resolve_model_id("main", True, True), "Q43-M6H-L18-RCAL")
        self.assertEqual(resolve_inherited("main", True, True), "Q3-M6H-L18-RCAL")

    def test_forecast_components_match_q3_l18_rcal(self):
        src = fixture()
        q3 = Forecasts(src, evening_load_correct=True, evening_residual_recalibrate=True)
        q4 = Forecasts(src, evening_load_correct=True, evening_residual_recalibrate=True)
        for day, hour in ((8, 0), (20, 6), (30, 12), (35, 18), (40, 18)):
            left, right = q3.decision(day, hour), q4.decision(day, hour)
            for key in ("load", "pv", "margin"):
                np.testing.assert_array_equal(left[key], right[key])
            self.assertEqual(left["risk_metadata"]["residual_source"], right["risk_metadata"]["residual_source"])

    def test_price_hats_identical_across_forecast_flags(self):
        src = fixture()
        for day in (0, 7, 20, 40):
            hat_r, meta_r = freeze_day_price_hat(src, day, price_mode=CAUSAL_S4_MEAN7)
            hat_c, meta_c = freeze_day_price_hat(src, day, price_mode=CAUSAL_S4_MEAN7)
            np.testing.assert_array_equal(hat_r, hat_c)
            self.assertEqual(meta_r["frozen_at"], "d 00:00")
            self.assertEqual(meta_c["estimator"], meta_r["estimator"])
            ticks = Forecasts(src, evening_load_correct=True,
                              evening_residual_recalibrate=True).decision(day, 18)["ticks"]
            price_r = ticks_planning_prices(
                src, day, ticks, price_mode=CAUSAL_S4_MEAN7, frozen_hat=hat_r,
            )
            price_c = ticks_planning_prices(
                src, day, ticks, price_mode=CAUSAL_S4_MEAN7, frozen_hat=hat_c,
            )
            np.testing.assert_array_equal(price_r, price_c)

    def test_default_off_run_matches_explicit_false_flags(self):
        src = fixture(12)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plain = run_policy(
                src, (6, 12, 18), SEED, root / "plain",
                revision="six_hour", days=8, price_mode=CAUSAL_S4_MEAN7, alpha=0.8,
            )
            off = run_policy(
                src, (6, 12, 18), SEED, root / "off",
                revision="six_hour", days=8, price_mode=CAUSAL_S4_MEAN7, alpha=0.8,
                evening_load_correct=False, evening_residual_recalibrate=False,
            )
            self.assertFalse(plain["evening_load_correct"])
            self.assertFalse(plain["evening_residual_recalibrate"])
            self.assertEqual(plain["hours"], [6, 12, 18])
            self.assertEqual(plain["price_mode"], CAUSAL_S4_MEAN7)
            self.assertEqual(plain["full_year"]["total_cost_yuan"], off["full_year"]["total_cost_yuan"])
            with np.load(root / "plain" / "slots.npz") as a, np.load(root / "off" / "slots.npz") as b:
                np.testing.assert_array_equal(a["qfinal"], b["qfinal"])
                np.testing.assert_array_equal(a["price_hat"], b["price_hat"])
            self.assertFalse((root / "plain" / "evening_residual_samples.npz").exists())

    def test_r_and_c_flags_are_isolated(self):
        src = fixture(16)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            control = run_policy(
                src, (6, 12, 18), SEED, root / "R",
                revision="six_hour", days=12, price_mode=CAUSAL_S4_MEAN7, alpha=0.8,
            )
            candidate = run_policy(
                src, (6, 12, 18), SEED, root / "C",
                revision="six_hour", days=12, price_mode=CAUSAL_S4_MEAN7, alpha=0.8,
                evening_load_correct=True, evening_residual_recalibrate=True,
            )
            self.assertFalse(control["evening_load_correct"])
            self.assertFalse(control["evening_residual_recalibrate"])
            self.assertTrue(candidate["evening_load_correct"])
            self.assertTrue(candidate["evening_residual_recalibrate"])
            self.assertFalse((root / "R" / "evening_residual_samples.npz").exists())
            self.assertTrue((root / "C" / "evening_residual_samples.npz").exists())
            with np.load(root / "R" / "slots.npz") as a, np.load(root / "C" / "slots.npz") as b:
                np.testing.assert_array_equal(a["price_hat"], b["price_hat"])
                self.assertGreater(float(np.max(np.abs(a["qfinal"] - b["qfinal"]))), 0.0)

    def test_causal_future_does_not_change_current_q4_decision(self):
        src = fixture()
        day, hour = 35, 18
        original = Forecasts(
            src, evening_load_correct=True, evening_residual_recalibrate=True,
        ).decision(day, hour)
        frozen, _ = freeze_day_price_hat(src, day, price_mode=CAUSAL_S4_MEAN7)
        original_price = ticks_planning_prices(
            src, day, original["ticks"], price_mode=CAUSAL_S4_MEAN7, frozen_hat=frozen,
        )
        issue = day * 144 + hour * 6
        changed = {key: value.copy() if hasattr(value, "copy") else value for key, value in src.items()}
        changed["load"].reshape(-1)[issue:] += 80
        changed["pv"].reshape(-1)[issue:] += 40
        changed["forecast_hourly_kw"][day, hour // 6 + 1:] += 999
        changed["forecast_hourly_kw"][day + 1:] += 999
        changed["prices"][day:] += 4.5
        after = Forecasts(
            changed, evening_load_correct=True, evening_residual_recalibrate=True,
        ).decision(day, hour)
        after_price = ticks_planning_prices(
            changed, day, after["ticks"], price_mode=CAUSAL_S4_MEAN7, frozen_hat=frozen,
        )
        for key in ("load", "pv", "margin"):
            np.testing.assert_array_equal(original[key], after[key])
        np.testing.assert_array_equal(original_price, after_price)
        if after["risk_metadata"]["latest_error_end"] is not None:
            self.assertLessEqual(
                after["risk_metadata"]["latest_error_end"], after["metadata"]["issued_at"],
            )

    def test_completed_afternoon_can_change_c_eighteen(self):
        src = fixture()
        day = 35
        before = Forecasts(
            src, evening_load_correct=True, evening_residual_recalibrate=True,
        ).decision(day, 18)
        src["load"][day, 71:107] += 18.0
        after = Forecasts(
            src, evening_load_correct=True, evening_residual_recalibrate=True,
        ).decision(day, 18)
        ticks = after["ticks"]
        same_evening = ((ticks - 1) // 144 == day) & ((ticks - 1) % 144 >= 107)
        np.testing.assert_allclose(
            after["load"][same_evening], before["load"][same_evening] + 18.0, atol=1e-12,
        )
        np.testing.assert_array_equal(after["pv"], before["pv"])


if __name__ == "__main__":
    unittest.main()

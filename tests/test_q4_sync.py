"""Q4 synchronization tests. Synthetic fixtures are not competition evidence."""
from __future__ import annotations

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from src.microgrid.main_run import replay
from src.microgrid.q2_forecast import V2_WEEKDAY4W_LOAD_PV7D
from src.microgrid.q3_sequential import run_policy
from src.microgrid.q4_price import (
    CAUSAL_S4_MEAN7,
    CAUSAL_S4_WEEKDAY4W,
    ORACLE_S4,
    S1_FIXED,
    forecast_completed_same_slot,
    forecast_weekday4_weighted,
    freeze_day_price_hat,
    planning_price_288,
    ticks_planning_prices,
)
from src.microgrid.time_axis import TIME_AXIS_ID


SEED = 20260910


def q2_fixture(days=12):
    slots = np.arange(144)
    load_day = 500.0 + 80.0 * np.sin(2 * np.pi * slots / 144)
    pv_day = np.maximum(0.0, 260.0 * np.sin(np.pi * (slots - 30) / 72))
    fixed = np.where((slots >= 48) & (slots < 126), 1.0, 0.45)
    loads = np.vstack([load_day + 3 * day for day in range(days)])
    pvs = np.vstack([pv_day * (1 + 0.01 * day) for day in range(days)])
    prices = np.vstack([fixed * (0.4 + 0.05 * day) for day in range(days)])
    return {
        "dates": np.asarray([
            (date(2025, 1, 1) + timedelta(days=day)).isoformat()
            for day in range(days)
        ]),
        "load": loads,
        "pv": pvs,
        "pv_kw": 6 * pvs,
        "prices": prices,
        "fixed_prices": fixed,
    }


def q3_fixture(days=3):
    src = {
        "load": np.full((days, 144), 500.0),
        "pv": np.full((days, 144), 100.0),
        "forecast_hourly_kw": np.full((days, 4, 24), 600.0),
        "dates": np.array([
            str(date(2025, 1, 1) + timedelta(days=i)) for i in range(days)
        ]),
        "fixed_prices": np.where(np.arange(144) < 72, 0.4, 1.0).astype(float),
        "prices": np.vstack([
            np.where(np.arange(144) < 72, 0.2 + 0.1 * day, 1.2 + 0.2 * day)
            for day in range(days)
        ]),
    }
    src["forecast_hourly_kw"][:, 1] = 900.0
    src["forecast_hourly_kw"][:, 2] = 300.0
    return src


class Q4PriceTests(unittest.TestCase):
    def test_same_slot_mean_uses_only_completed_days(self):
        history = np.array([[1.0] * 144, [3.0] * 144])
        hat, meta = forecast_completed_same_slot(history, window=7)
        np.testing.assert_allclose(hat, 2.0)
        self.assertTrue(meta["causal"])
        self.assertEqual(meta["window_days"], 2)
        empty, cold = forecast_completed_same_slot(np.zeros((0, 144)))
        np.testing.assert_array_equal(empty, 1.0)
        self.assertEqual(cold["estimator"], "NO_HISTORY_NEUTRAL_WEIGHT")

    def test_q43_causal_ticks_ignore_future_actual_prices(self):
        src = q3_fixture(3)
        frozen, meta = freeze_day_price_hat(src, 2, price_mode=CAUSAL_S4_MEAN7)
        self.assertEqual(meta["frozen_at"], "d 00:00")
        ticks = np.arange(2 * 144 + 1, 2 * 144 + 5)
        causal = ticks_planning_prices(
            src, 2, ticks, price_mode=CAUSAL_S4_MEAN7, frozen_hat=frozen,
        )
        src["prices"][2:] += 9.0
        changed = ticks_planning_prices(
            src, 2, ticks, price_mode=CAUSAL_S4_MEAN7, frozen_hat=frozen,
        )
        np.testing.assert_array_equal(causal, changed)
        oracle = ticks_planning_prices(
            src, 2, ticks, price_mode=ORACLE_S4, frozen_hat=None,
        )
        self.assertTrue(np.max(np.abs(oracle - causal)) > 1.0)

    def test_weekday4_full_history_uses_fixed_raw_weights(self):
        history = np.vstack([np.full(144, float(day + 1)) for day in range(29)])
        hat, meta = forecast_weekday4_weighted(history, np.arange(29), 28)
        expected = 0.4 * 22 + 0.3 * 15 + 0.2 * 8 + 0.1 * 1
        np.testing.assert_allclose(hat, expected)
        self.assertEqual(meta["raw_weights"], [0.4, 0.3, 0.2, 0.1])
        np.testing.assert_allclose(meta["normalized_weights"], [0.4, 0.3, 0.2, 0.1])
        self.assertEqual(meta["fallback_mode"], "same_weekday_weighted_renormalized")
        self.assertEqual(meta["historical_indices_used"], [21, 14, 7, 0])

    def test_weekday4_missing_week_renormalizes_remaining_raw_weights(self):
        keep = [i for i in range(29) if i != 21]
        history = np.vstack([np.full(144, float(day + 1)) for day in keep])
        hat, meta = forecast_weekday4_weighted(history, np.asarray(keep), 28)
        expected = (0.3 * 15 + 0.2 * 8 + 0.1 * 1) / 0.6
        np.testing.assert_allclose(hat, expected)
        self.assertEqual(meta["raw_weights"], [0.3, 0.2, 0.1])
        np.testing.assert_allclose(meta["normalized_weights"], [0.3 / 0.6, 0.2 / 0.6, 0.1 / 0.6])
        self.assertNotEqual(tuple(meta["normalized_weights"]), (0.5, 1.0 / 3.0, 1.0 / 6.0))

    def test_weekday4_without_same_weekday_falls_back_to_seven_day_mean(self):
        history = np.vstack([np.full(144, float(day + 1)) for day in range(3)])
        hat, meta = forecast_weekday4_weighted(history, np.arange(3), 3)
        np.testing.assert_allclose(hat, 2.0)
        self.assertEqual(meta["fallback_mode"], "recent_7_complete_days_same_slot_mean")
        empty, cold = forecast_weekday4_weighted(np.zeros((0, 144)), np.zeros(0, dtype=int), 0)
        np.testing.assert_array_equal(empty, 1.0)
        self.assertEqual(cold["estimator"], "NO_HISTORY_NEUTRAL_WEIGHT")
        self.assertTrue(cold["exclude_from_forecast_error"])

    def test_weekday4_is_per_slot_not_daily_average(self):
        history = np.vstack([
            np.arange(144, dtype=float) + 10 * day + 1.0 for day in range(29)
        ])
        hat, _ = forecast_weekday4_weighted(history, np.arange(29), 28)
        expected10 = (
            0.4 * history[21, 10] + 0.3 * history[14, 10]
            + 0.2 * history[7, 10] + 0.1 * history[0, 10]
        )
        self.assertAlmostEqual(hat[10], expected10)
        self.assertFalse(np.allclose(hat, np.full(144, hat.mean())))

    def test_q42_weekday4_lookahead_uses_next_weekday(self):
        source = q2_fixture(130)
        source["prices"] = np.vstack([
            np.full(144, float(day + 1)) for day in range(130)
        ])
        from src.microgrid.main_policy import source_view
        view = source_view(
            source, 120, include_pv_forecast=False, variable_prices=True,
            forecast_policy=V2_WEEKDAY4W_LOAD_PV7D, time_axis=TIME_AXIS_ID,
        )
        weekday, meta = planning_price_288(
            view, scenario="Q4.2", price_mode=CAUSAL_S4_WEEKDAY4W,
        )
        mean7, mean_meta = planning_price_288(
            view, scenario="Q4.2", price_mode=CAUSAL_S4_MEAN7,
        )
        thursday = 0.4 * 114 + 0.3 * 107 + 0.2 * 100 + 0.1 * 93
        friday = 0.4 * 115 + 0.3 * 108 + 0.2 * 101 + 0.1 * 94
        np.testing.assert_allclose(weekday[:144], thursday)
        np.testing.assert_allclose(weekday[144:], friday)
        self.assertEqual(meta["lookahead_price"], "target_weekday4_weighted_not_copied")
        self.assertEqual(meta["current_day"]["historical_indices_used"], [113, 106, 99, 92])
        self.assertEqual(meta["lookahead_day"]["historical_indices_used"], [114, 107, 100, 93])
        np.testing.assert_array_equal(mean7[:144], mean7[144:])
        self.assertEqual(
            mean_meta["lookahead_price"],
            "repeat_same_slot_causal_forecast_frozen_at_d_00:00",
        )
        self.assertEqual(str(source["dates"][120]), "2025-05-01")

    def test_q43_weekday4_intraday_keeps_midnight_frozen_table(self):
        src = q3_fixture(40)
        src["prices"] = np.vstack([np.full(144, float(day + 1)) for day in range(40)])
        frozen, meta = freeze_day_price_hat(src, 28, price_mode=CAUSAL_S4_WEEKDAY4W)
        self.assertEqual(frozen.shape, (3, 144))
        self.assertEqual(meta["frozen_at"], "d 00:00")
        ticks = np.arange(28 * 144 + 1, 28 * 144 + 288)
        original = ticks_planning_prices(
            src, 28, ticks, price_mode=CAUSAL_S4_WEEKDAY4W, frozen_hat=frozen,
        )
        src["prices"][28:] *= 5.0
        after = ticks_planning_prices(
            src, 28, ticks, price_mode=CAUSAL_S4_WEEKDAY4W, frozen_hat=frozen,
        )
        np.testing.assert_array_equal(original, after)
        np.testing.assert_allclose(frozen[0], 0.4 * 22 + 0.3 * 15 + 0.2 * 8 + 0.1 * 1)
        np.testing.assert_allclose(frozen[1], 0.4 * 23 + 0.3 * 16 + 0.2 * 9 + 0.1 * 2)
        self.assertFalse(np.allclose(frozen[0], frozen[1]))


class Q42SyncTests(unittest.TestCase):
    def test_q42_r_inherits_v2_288_and_unclipped_residual(self):
        arrays, versions, diagnostics = replay(
            q2_fixture(), "Q4.2", "risk", SEED, allowed_updates=(),
            forecast_policy=V2_WEEKDAY4W_LOAD_PV7D, time_axis=TIME_AXIS_ID,
            price_mode=CAUSAL_S4_MEAN7,
        )
        mature = versions[8]
        self.assertEqual(mature["model"], "Q42-R")
        self.assertEqual(len(mature["g"]), 144)
        self.assertEqual(len(mature["lookahead_not_committed"]["g"]), 144)
        self.assertEqual(diagnostics[8]["horizon_slots"], 288)
        self.assertEqual(diagnostics[8]["committed_slots"], 144)
        self.assertEqual(diagnostics[8]["forecast_policy"], V2_WEEKDAY4W_LOAD_PV7D)
        self.assertEqual(diagnostics[8]["residual_quantile_alpha"], 0.8)
        self.assertEqual(
            diagnostics[8]["residual_quantile_definition"],
            "nearest_rank_ceil_alpha_n_unclipped",
        )
        self.assertFalse(diagnostics[8]["lookahead_billed"])
        self.assertEqual(arrays["g"].shape, (12, 144))
        np.testing.assert_allclose(arrays["energy"][0, 0], 6000.0)
        np.testing.assert_allclose(
            arrays["energy"][1:, 0], arrays["energy"][:-1, -1], atol=1e-8
        )

    def test_future_s4_price_does_not_enter_q42_plan(self):
        source = q2_fixture()
        original = replay(
            source, "Q4.2", "risk", SEED, allowed_updates=(),
            start_day=8, end_day=9, initial_energy=6000.0,
            forecast_policy=V2_WEEKDAY4W_LOAD_PV7D, time_axis=TIME_AXIS_ID,
            price_mode=CAUSAL_S4_MEAN7,
        )
        changed = {
            key: np.array(value, copy=True) if isinstance(value, np.ndarray) else value
            for key, value in source.items()
        }
        changed["prices"][8:] *= 4.0
        perturbed = replay(
            changed, "Q4.2", "risk", SEED, allowed_updates=(),
            start_day=8, end_day=9, initial_energy=6000.0,
            forecast_policy=V2_WEEKDAY4W_LOAD_PV7D, time_axis=TIME_AXIS_ID,
            price_mode=CAUSAL_S4_MEAN7,
        )
        np.testing.assert_array_equal(original[1][0]["new_g"], perturbed[1][0]["new_g"])
        np.testing.assert_array_equal(original[1][0]["price_hat"], perturbed[1][0]["price_hat"])
        self.assertFalse(np.allclose(original[0]["price"][0], perturbed[0]["price"][0]))
        self.assertGreater(float(perturbed[0]["total_cost"].sum()), float(original[0]["total_cost"].sum()))

    def test_q42_b_and_m_use_v2_and_actual_settlement(self):
        source = q2_fixture(9)
        for candidate in ("baseline", "main"):
            arrays, versions, _ = replay(
                source, "Q4.2", candidate, SEED, allowed_updates=(),
                forecast_policy=V2_WEEKDAY4W_LOAD_PV7D, time_axis=TIME_AXIS_ID,
                price_mode=CAUSAL_S4_MEAN7,
            )
            self.assertEqual(versions[1]["diagnostics"]["forecast_policy"], V2_WEEKDAY4W_LOAD_PV7D)
            np.testing.assert_array_equal(arrays["price"][3], source["prices"][3])
            self.assertFalse(np.allclose(arrays["price_hat"][3], source["prices"][3]))
            np.testing.assert_allclose(
                arrays["emergency_cost"][3], 5 * source["prices"][3] * arrays["u"][3]
            )

    def test_q42_weekday4_future_s4_does_not_enter_plan(self):
        source = q2_fixture(40)
        source["prices"] = np.vstack([
            np.full(144, 0.4 + 0.01 * day) for day in range(40)
        ])
        original = replay(
            source, "Q4.2", "risk", SEED, allowed_updates=(),
            start_day=28, end_day=29, initial_energy=6000.0,
            forecast_policy=V2_WEEKDAY4W_LOAD_PV7D, time_axis=TIME_AXIS_ID,
            price_mode=CAUSAL_S4_WEEKDAY4W,
        )
        changed = {
            key: np.array(value, copy=True) if isinstance(value, np.ndarray) else value
            for key, value in source.items()
        }
        changed["prices"][28:] *= 4.0
        perturbed = replay(
            changed, "Q4.2", "risk", SEED, allowed_updates=(),
            start_day=28, end_day=29, initial_energy=6000.0,
            forecast_policy=V2_WEEKDAY4W_LOAD_PV7D, time_axis=TIME_AXIS_ID,
            price_mode=CAUSAL_S4_WEEKDAY4W,
        )
        np.testing.assert_array_equal(original[1][0]["new_g"], perturbed[1][0]["new_g"])
        np.testing.assert_array_equal(original[1][0]["price_hat"], perturbed[1][0]["price_hat"])
        self.assertEqual(
            original[2][0]["tariff_288"], "target_weekday4_weighted_not_copied",
        )
        self.assertGreater(
            float(perturbed[0]["total_cost"].sum()), float(original[0]["total_cost"].sum())
        )


class Q43SyncTests(unittest.TestCase):
    def test_q3_default_still_runs_without_s4_prices(self):
        src = q3_fixture(2)
        src.pop("prices")
        with tempfile.TemporaryDirectory() as tmp:
            metrics = run_policy(
                src, (12,), SEED, Path(tmp) / "q3", revision="remaining", days=2,
                price_mode=S1_FIXED,
            )
        self.assertEqual(metrics["price_mode"], S1_FIXED)

    def test_bseq_remaining_vs_m6h_block(self):
        src = q3_fixture(2)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bseq = run_policy(
                src, (6, 12, 18), SEED, root / "bseq",
                revision="remaining", days=2, price_mode=CAUSAL_S4_MEAN7,
            )
            m6h = run_policy(
                src, (6, 12, 18), SEED, root / "m6h",
                revision="six_hour", days=2, price_mode=CAUSAL_S4_MEAN7,
            )
            bseq_v = [
                json_load(root / "bseq" / "versions.jsonl")[i]
                for i in range(4)
            ]
            m6h_v = [
                json_load(root / "m6h" / "versions.jsonl")[i]
                for i in range(4)
            ]
        self.assertEqual(bseq["revision"], "remaining")
        self.assertEqual(m6h["revision"], "six_hour")
        q_bseq_06 = np.array(bseq_v[1]["q"])
        q_m6h_06 = np.array(m6h_v[1]["q"])
        q0 = np.array(bseq_v[0]["q"])
        np.testing.assert_array_equal(q_m6h_06[:35], q0[:35])
        np.testing.assert_array_equal(q_m6h_06[71:], q0[71:])
        self.assertEqual(m6h_v[1]["submit_end_slot"], 71)
        self.assertEqual(bseq_v[1]["submit_end_slot"], 144)

    def test_intraday_release_does_not_see_future_actual_price(self):
        src = q3_fixture(2)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = run_policy(
                src, (6,), SEED, root / "orig",
                revision="six_hour", days=2, price_mode=CAUSAL_S4_MEAN7,
            )
            leaked = {
                key: (np.array(value, copy=True) if isinstance(value, np.ndarray) else value)
                for key, value in src.items()
            }
            leaked["prices"][1, 35:] *= 5.0
            changed = run_policy(
                leaked, (6,), SEED, root / "chg",
                revision="six_hour", days=2, price_mode=CAUSAL_S4_MEAN7,
            )
            q_orig = json_load(root / "orig" / "versions.jsonl")
            q_chg = json_load(root / "chg" / "versions.jsonl")
        np.testing.assert_array_equal(q_orig[3]["q"], q_chg[3]["q"])
        self.assertEqual(original["price_mode"], CAUSAL_S4_MEAN7)
        self.assertEqual(changed["price_mode"], CAUSAL_S4_MEAN7)

    def test_weekday4_intraday_release_does_not_see_future_actual_price(self):
        src = q3_fixture(2)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = run_policy(
                src, (6,), SEED, root / "orig",
                revision="six_hour", days=2, price_mode=CAUSAL_S4_WEEKDAY4W,
            )
            leaked = {
                key: (np.array(value, copy=True) if isinstance(value, np.ndarray) else value)
                for key, value in src.items()
            }
            leaked["prices"][1, 35:] *= 5.0
            changed = run_policy(
                leaked, (6,), SEED, root / "chg",
                revision="six_hour", days=2, price_mode=CAUSAL_S4_WEEKDAY4W,
            )
            q_orig = json_load(root / "orig" / "versions.jsonl")
            q_chg = json_load(root / "chg" / "versions.jsonl")
        np.testing.assert_array_equal(q_orig[3]["q"], q_chg[3]["q"])
        self.assertEqual(original["price_mode"], CAUSAL_S4_WEEKDAY4W)
        self.assertEqual(changed["price_mode"], CAUSAL_S4_WEEKDAY4W)
        self.assertEqual(q_orig[2]["price_source"]["frozen_at"], "d 00:00")
        self.assertEqual(q_orig[3]["price_source"]["frozen_at"], "d 00:00")
        self.assertEqual(q_orig[2]["price_source"]["estimator"], "weekday4_weighted")

    def test_settlement_uses_actual_s4_and_ledger_identity(self):
        src = q3_fixture(2)
        with tempfile.TemporaryDirectory() as tmp:
            run_policy(
                src, (6, 12, 18), SEED, Path(tmp) / "run",
                revision="remaining", days=2, price_mode=CAUSAL_S4_MEAN7,
            )
            with np.load(Path(tmp) / "run" / "slots.npz") as slots:
                price = np.array(slots["price"][1], copy=True)
                price_hat = np.array(slots["price_hat"][1], copy=True)
                emergency = np.array(slots["emergency"][1], copy=True)
            daily = json_read(Path(tmp) / "run" / "daily.json")
        np.testing.assert_array_equal(price, src["prices"][1])
        self.assertFalse(np.allclose(price_hat, src["prices"][1]))
        row = daily[1]
        ordinary = (
            row["original_plan_cost_yuan"] + row["refund_yuan"]
            + row["breach_penalty_yuan"] + row["upward_adjustment_cost_yuan"]
        )
        self.assertAlmostEqual(ordinary, row["ordinary_settlement_yuan"], places=6)
        self.assertAlmostEqual(
            row["total_cost_yuan"],
            ordinary + 5.0 * float(np.dot(src["prices"][1], emergency)),
            places=6,
        )


def json_load(path):
    import json
    rows = []
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            rows.append(json.loads(line))
    return rows


def json_read(path):
    import json
    return json.loads(Path(path).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

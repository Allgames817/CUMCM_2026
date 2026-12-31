import unittest
from datetime import date, timedelta

import numpy as np

from src.microgrid.main_policy import residual_quantile
from src.microgrid.main_run import replay
from src.microgrid.physics import replay_day
from src.microgrid.q2_forecast import (
    V1_7D_SAME_SLOT,
    V2_WEEKDAY4W_LOAD_PV7D,
    issue_point_forecast,
)


SEED = 20260910


def fixture(days=12):
    slots = np.arange(144)
    load_day = 500.0 + 80.0 * np.sin(2 * np.pi * slots / 144)
    pv_day = np.maximum(0.0, 260.0 * np.sin(np.pi * (slots - 30) / 72))
    fixed = np.where((slots >= 48) & (slots < 126), 1.0, 0.45)
    loads = np.vstack([load_day + 3 * day for day in range(days)])
    pvs = np.vstack([pv_day * (1 + 0.01 * day) for day in range(days)])
    return {
        "dates": np.asarray([
            (date(2025, 1, 2) + timedelta(days=day)).isoformat()
            for day in range(days)
        ]),
        "load": loads,
        "pv": pvs,
        "pv_kw": 6 * pvs,
        "prices": np.tile(fixed, (days, 1)),
        "fixed_prices": fixed,
    }


class Q2RiskRollingTests(unittest.TestCase):
    def test_v2_exact_weights_partial_history_and_fallbacks(self):
        source = fixture(35)
        view = {
            "history_load": source["load"][:28],
            "history_pv": source["pv"][:28],
            "history_dates": source["dates"][:28],
            "history_day_indices": np.arange(28),
            "issue_day_index": 28,
            "issue_date": source["dates"][28],
        }
        issued = issue_point_forecast(view, V2_WEEKDAY4W_LOAD_PV7D)
        expected = sum(
            weight * source["load"][28-lag]
            for weight, lag in zip((0.4, 0.3, 0.2, 0.1), (7, 14, 21, 28))
        )
        np.testing.assert_allclose(issued["load_hat"], expected)
        self.assertEqual(issued["metadata"]["number_same_weekday_samples"], 4)
        np.testing.assert_allclose(
            issued["metadata"]["load_normalized_weights"], [0.4, 0.3, 0.2, 0.1]
        )

        partial = {**view, "history_load": source["load"][:14],
                   "history_pv": source["pv"][:14], "history_dates": source["dates"][:14],
                   "history_day_indices": np.arange(14), "issue_day_index": 14,
                   "issue_date": source["dates"][14]}
        partial_issued = issue_point_forecast(partial, V2_WEEKDAY4W_LOAD_PV7D)
        np.testing.assert_allclose(
            partial_issued["load_hat"],
            (0.4 * source["load"][7] + 0.3 * source["load"][0]) / 0.7,
        )
        self.assertEqual(partial_issued["metadata"]["number_same_weekday_samples"], 2)

        fallback = {**view, "history_load": source["load"][:6],
                    "history_pv": source["pv"][:6], "history_dates": source["dates"][:6],
                    "history_day_indices": np.arange(6), "issue_day_index": 6,
                    "issue_date": source["dates"][6]}
        fallback_issued = issue_point_forecast(fallback, V2_WEEKDAY4W_LOAD_PV7D)
        np.testing.assert_allclose(fallback_issued["load_hat"], source["load"][:6].mean(axis=0))
        self.assertEqual(
            fallback_issued["metadata"]["fallback_mode"],
            "recent_7_complete_days_same_slot_mean",
        )

    def test_unclipped_nearest_rank_quantile_and_cold_start(self):
        negative = [np.full(144, value) for value in (-9, -8, -7, -6, -5, -4, -3)]
        correction, samples = residual_quantile(negative, alpha=0.8)
        self.assertEqual(samples, 7)
        np.testing.assert_array_equal(correction, -4.0)  # ceil(.8*7)=6
        cold, samples = residual_quantile(negative[:6], alpha=0.8)
        self.assertEqual(samples, 6)
        np.testing.assert_array_equal(cold, 0.0)

    def test_288_slot_plan_commits_only_first_day(self):
        arrays, versions, diagnostics = replay(
            fixture(), "Q2", "risk", SEED, allowed_updates=(),
        )
        mature = versions[8]
        self.assertEqual(len(mature["g"]), 144)
        self.assertEqual(len(mature["new_g"]), 144)
        self.assertEqual(len(mature["lookahead_not_committed"]["g"]), 144)
        self.assertEqual(len(mature["lookahead_not_committed"]["energy"]), 145)
        self.assertEqual(diagnostics[8]["horizon_slots"], 288)
        self.assertEqual(diagnostics[8]["committed_slots"], 144)
        self.assertFalse(diagnostics[8]["lookahead_billed"])
        self.assertEqual(arrays["g"].shape, (12, 144))
        self.assertTrue(np.isfinite(arrays["total_cost"]).all())

    def test_future_actual_change_does_not_change_current_commitment(self):
        source = fixture()
        original = replay(
            source, "Q2", "risk", SEED, allowed_updates=(),
            start_day=8, end_day=9, initial_energy=6000.0,
        )[1][0]
        changed = {key: np.array(value, copy=True) if isinstance(value, np.ndarray)
                   else value for key, value in source.items()}
        changed["load"][8:] += 9999.0
        changed["pv"][8:] *= 0.0
        perturbed = replay(
            changed, "Q2", "risk", SEED, allowed_updates=(),
            start_day=8, end_day=9, initial_energy=6000.0,
        )[1][0]
        np.testing.assert_array_equal(original["new_g"], perturbed["new_g"])
        np.testing.assert_array_equal(original["energy"], perturbed["energy"])
        np.testing.assert_array_equal(
            original["lookahead_not_committed"]["g"],
            perturbed["lookahead_not_committed"]["g"],
        )

    def test_v2_current_and_next_day_forecasts_are_causal(self):
        source = fixture(45)
        original = replay(
            source, "Q2", "risk", SEED, allowed_updates=(),
            start_day=35, end_day=36, initial_energy=6000.0,
            forecast_policy=V2_WEEKDAY4W_LOAD_PV7D,
        )[1][0]
        changed = {key: np.array(value, copy=True) if isinstance(value, np.ndarray)
                   else value for key, value in source.items()}
        changed["load"][35:37] += 12345.0
        changed["pv"][35:37] *= 0.01
        perturbed = replay(
            changed, "Q2", "risk", SEED, allowed_updates=(),
            start_day=35, end_day=36, initial_energy=6000.0,
            forecast_policy=V2_WEEKDAY4W_LOAD_PV7D,
        )[1][0]
        for key in ("load_hat", "pv_hat", "new_g"):
            np.testing.assert_array_equal(original[key], perturbed[key])
        for key in ("point_load_hat", "point_pv_hat", "g"):
            np.testing.assert_array_equal(
                original["lookahead_not_committed"][key],
                perturbed["lookahead_not_committed"][key],
            )
        lookahead_meta = original["forecast_metadata"]["lookahead_day"]
        self.assertNotIn(str(source["dates"][35]), lookahead_meta["load_historical_dates_used"])
        self.assertNotIn(str(source["dates"][35]), lookahead_meta["pv_historical_dates_used"])

    def test_v2_risk_quantile_uses_matching_mature_v2_residuals(self):
        source = fixture(45)
        v1_arrays = replay(
            source, "Q2", "risk", SEED, allowed_updates=(),
            forecast_policy=V1_7D_SAME_SLOT,
        )[0]
        v2_arrays, versions, diagnostics = replay(
            source, "Q2", "risk", SEED, allowed_updates=(),
            forecast_policy=V2_WEEKDAY4W_LOAD_PV7D,
        )
        day = 35
        v2_residuals = (
            v2_arrays["load"] - v2_arrays["pv"]
            - (v2_arrays["load_hat_initial"] - v2_arrays["pv_hat_initial"])
        )
        pool = v2_residuals[max(1, day-28):day]
        rank = int(np.ceil(0.8 * len(pool))) - 1
        expected = np.sort(pool, axis=0)[rank]
        np.testing.assert_allclose(v2_arrays["buffer_kwh"][day], expected)
        self.assertFalse(np.array_equal(
            v1_arrays["load_hat_initial"][day], v2_arrays["load_hat_initial"][day]
        ))
        self.assertEqual(versions[day]["forecast_policy"], V2_WEEKDAY4W_LOAD_PV7D)
        self.assertEqual(
            diagnostics[day]["residual_forecast_policy"],
            V2_WEEKDAY4W_LOAD_PV7D,
        )

    def test_physical_execution_and_exact_five_times_settlement(self):
        slot = replay_day(
            [120.0], [20.0], [0.5], [80.0], [6000.0, 6000.0],
            6000.0, storage_enabled=False,
        )
        self.assertEqual(slot["u"][0], 20.0)
        self.assertEqual(slot["metrics"]["ordinary_cost"], 40.0)
        self.assertEqual(slot["metrics"]["emergency_cost"], 50.0)
        self.assertEqual(slot["metrics"]["total_cost"], 90.0)
        self.assertTrue(slot["metrics"]["constraints_passed"])


if __name__ == "__main__":
    unittest.main()

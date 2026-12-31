"""Q4.2 CPLUS experiment regressions. Synthetic fixtures are not competition evidence."""
from __future__ import annotations

import argparse
import unittest
from pathlib import Path

import numpy as np

from src.microgrid.main_run import replay
from src.microgrid.physics import FEEDBACK_CPLUS, FEEDBACK_TARGET_INVENTORY, replay_day
from src.microgrid.q2_forecast import V2_WEEKDAY4W_LOAD_PV7D
from src.microgrid.q4_2_start_rerun import Q42_DEFAULT_ALPHA, Q42_DEFAULT_CANDIDATE
from src.microgrid.q4_price import CAUSAL_S4_MEAN7, CAUSAL_S4_WEEKDAY4W
from src.microgrid.time_axis import TIME_AXIS_ID

from tests.test_q4_sync import SEED, q2_fixture


def _parser():
    import src.microgrid.q4_2_start_rerun as module
    parser = argparse.ArgumentParser()
    # Reconstruct the production parser without executing run().
    parser.add_argument("--candidate", choices=("baseline", "main", "risk"),
                        default=Q42_DEFAULT_CANDIDATE)
    parser.add_argument("--alpha", type=float, default=Q42_DEFAULT_ALPHA)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--forecast-policy", default=V2_WEEKDAY4W_LOAD_PV7D)
    parser.add_argument("--price-mode", default=CAUSAL_S4_MEAN7)
    parser.add_argument(
        "--feedback-rule",
        choices=(FEEDBACK_TARGET_INVENTORY, FEEDBACK_CPLUS),
        default=FEEDBACK_TARGET_INVENTORY,
    )
    parser.add_argument("--days", type=int, default=365)
    return parser


class Q42CplusCliTests(unittest.TestCase):
    def test_feedback_rule_defaults_to_target_inventory(self):
        parsed = _parser().parse_args([
            "--run-id", "x", "--inputs", "in.npz", "--output-dir", "out",
        ])
        self.assertEqual(parsed.feedback_rule, FEEDBACK_TARGET_INVENTORY)
        self.assertEqual(parsed.price_mode, CAUSAL_S4_MEAN7)
        self.assertEqual(parsed.candidate, "risk")
        self.assertEqual(parsed.alpha, 0.8)


class Q42CplusRuleTests(unittest.TestCase):
    def test_same_state_surplus_cplus_charges_not_less(self):
        kwargs = dict(
            load_kwh=[0.0], pv_kwh=[90.0], prices=[0.8], ordinary_g=[10.0],
            target_energy=[6000.0, 6000.0], initial_energy=6000.0,
            storage_enabled=True,
        )
        target = replay_day(**kwargs, feedback_rule=FEEDBACK_TARGET_INVENTORY)
        cplus = replay_day(**kwargs, feedback_rule=FEEDBACK_CPLUS)
        self.assertGreaterEqual(cplus["c"][0] + 1e-12, target["c"][0])
        self.assertAlmostEqual(target["c"][0], 0.0)
        self.assertAlmostEqual(cplus["c"][0], 100.0)
        self.assertAlmostEqual(cplus["b"][0], 0.0)
        self.assertAlmostEqual(cplus["u"][0], 0.0)

    def test_same_state_deficit_matches_target_inventory(self):
        kwargs = dict(
            load_kwh=[120.0], pv_kwh=[0.0], prices=[0.8], ordinary_g=[20.0],
            target_energy=[6000.0, 5900.0], initial_energy=6000.0,
            storage_enabled=True,
        )
        target = replay_day(**kwargs, feedback_rule=FEEDBACK_TARGET_INVENTORY)
        cplus = replay_day(**kwargs, feedback_rule=FEEDBACK_CPLUS)
        np.testing.assert_allclose(cplus["b"], target["b"])
        np.testing.assert_allclose(cplus["u"], target["u"])
        np.testing.assert_allclose(cplus["c"], target["c"])


class Q42CplusReplayTests(unittest.TestCase):
    def test_q42_cplus_changes_execution_not_default_path(self):
        source = q2_fixture(12)
        common = dict(
            allowed_updates=(),
            forecast_policy=V2_WEEKDAY4W_LOAD_PV7D,
            time_axis=TIME_AXIS_ID,
            price_mode=CAUSAL_S4_MEAN7,
        )
        target, t_ver, _ = replay(source, "Q4.2", "risk", SEED, **common)
        cplus, _, _ = replay(
            source, "Q4.2", "risk", SEED, **common, feedback_rule=FEEDBACK_CPLUS,
        )
        default, _, _ = replay(source, "Q4.2", "risk", SEED, **common)
        np.testing.assert_array_equal(target["g"], default["g"])
        np.testing.assert_array_equal(target["c"], default["c"])
        np.testing.assert_array_equal(target["load_hat"], cplus["load_hat"])
        np.testing.assert_array_equal(target["pv_hat"], cplus["pv_hat"])
        np.testing.assert_array_equal(target["price_hat"], cplus["price_hat"])
        self.assertEqual(t_ver[0]["model"], "Q42-R")
        self.assertGreaterEqual(float(cplus["c"].sum()) + 1e-12, float(target["c"].sum()))
        if np.allclose(cplus["c"], target["c"]):
            np.testing.assert_allclose(cplus["energy"], target["energy"])
        else:
            self.assertFalse(np.allclose(cplus["energy"], target["energy"]))

    def test_same_price_mode_keeps_published_price_hat(self):
        source = q2_fixture(16)
        for mode in (CAUSAL_S4_MEAN7, CAUSAL_S4_WEEKDAY4W):
            common = dict(
                allowed_updates=(),
                forecast_policy=V2_WEEKDAY4W_LOAD_PV7D,
                time_axis=TIME_AXIS_ID,
                price_mode=mode,
            )
            target, _, _ = replay(source, "Q4.2", "risk", SEED, **common)
            cplus, _, _ = replay(
                source, "Q4.2", "risk", SEED, **common, feedback_rule=FEEDBACK_CPLUS,
            )
            np.testing.assert_array_equal(target["price_hat"], cplus["price_hat"])
            np.testing.assert_array_equal(target["load_hat"], cplus["load_hat"])
            np.testing.assert_array_equal(target["pv_hat"], cplus["pv_hat"])

    def test_future_s4_does_not_enter_either_feedback_rule(self):
        source = q2_fixture(40)
        for mode, start in ((CAUSAL_S4_MEAN7, 8), (CAUSAL_S4_WEEKDAY4W, 28)):
            for rule in (FEEDBACK_TARGET_INVENTORY, FEEDBACK_CPLUS):
                common = dict(
                    allowed_updates=(),
                    start_day=start, end_day=start + 1, initial_energy=6000.0,
                    forecast_policy=V2_WEEKDAY4W_LOAD_PV7D,
                    time_axis=TIME_AXIS_ID,
                    price_mode=mode,
                    feedback_rule=rule,
                )
                original = replay(source, "Q4.2", "risk", SEED, **common)
                changed = {
                    key: np.array(value, copy=True) if isinstance(value, np.ndarray)
                    else value
                    for key, value in source.items()
                }
                changed["prices"][start:] *= 4.0
                perturbed = replay(changed, "Q4.2", "risk", SEED, **common)
                np.testing.assert_array_equal(
                    original[1][0]["new_g"], perturbed[1][0]["new_g"],
                )
                np.testing.assert_array_equal(
                    original[1][0]["price_hat"], perturbed[1][0]["price_hat"],
                )
                self.assertFalse(np.allclose(original[0]["price"][0], perturbed[0]["price"][0]))


if __name__ == "__main__":
    unittest.main()

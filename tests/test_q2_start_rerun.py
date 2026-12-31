import unittest

import numpy as np

from src.microgrid.physics import FEEDBACK_CPLUS, FEEDBACK_TARGET_INVENTORY
from src.microgrid.q2_forecast import V2_WEEKDAY4W_LOAD_PV7D
from src.microgrid.q2_start_rerun import (
    Q2_DEFAULT_FORECAST_POLICY,
    build_calendar_source,
    build_planning_row_source,
    january_first_known_ledger,
)
from src.microgrid.time_axis import E0_KWH, TIME_AXIS_ID


class FakeSource(dict):
    pass


class Q2StartRerunTests(unittest.TestCase):
    def test_production_default_forecast_policy_is_v2(self):
        self.assertEqual(Q2_DEFAULT_FORECAST_POLICY, V2_WEEKDAY4W_LOAD_PV7D)

    def test_cplus_is_opt_in_not_the_shared_default(self):
        self.assertEqual(FEEDBACK_TARGET_INVENTORY, "target_inventory")
        self.assertEqual(FEEDBACK_CPLUS, "cplus")
        self.assertNotEqual(FEEDBACK_CPLUS, FEEDBACK_TARGET_INVENTORY)

    def source(self):
        days = 365
        base = np.arange(days * 144, dtype=float).reshape(days, 144)
        return FakeSource(
            dates=np.asarray(
                ["2025-01-01", *[f"day-{index}" for index in range(1, days)]]
            ),
            load=base + 1000,
            pv=base,
            pv_kw=base * 6,
            prices=base / 1000 + 0.1,
            fixed_prices=np.arange(144, dtype=float) / 100 + 0.1,
        )

    def test_adjacent_date_mapping_and_fixed_price_rotation(self):
        raw = self.source()
        source, boundary = build_calendar_source(raw)
        self.assertEqual(len(source["dates"]), 364)
        self.assertEqual(source["load"][0, 0], raw["load"][0, -1])
        self.assertEqual(source["load"][0, 1], raw["load"][1, 0])
        self.assertEqual(source["fixed_prices"][0], raw["fixed_prices"][-1])
        self.assertEqual(source["fixed_prices"][1], raw["fixed_prices"][0])
        self.assertFalse(boundary["unknown_values_imputed"])

    def test_jan1_ledger_uses_only_143_known_slots(self):
        raw = self.source()
        source, _ = build_calendar_source(raw)
        ledger = january_first_known_ledger(raw, source["fixed_prices"])
        self.assertEqual(ledger["known_slots"], 143)
        self.assertEqual(ledger["excluded_unknown_slots"], 1)
        self.assertEqual(ledger["energy_end_kwh"], 6000)
        self.assertTrue(ledger["known_slots_physical_pass"])

    def test_planning_row_source_keeps_365_identity_rows(self):
        raw = self.source()
        source, boundary = build_planning_row_source(raw)
        self.assertEqual(len(source["dates"]), 365)
        self.assertEqual(str(source["dates"][0]), "2025-01-01")
        np.testing.assert_array_equal(source["load"], raw["load"])
        np.testing.assert_array_equal(source["fixed_prices"], raw["fixed_prices"])
        self.assertEqual(boundary["time_axis"], TIME_AXIS_ID)
        self.assertEqual(boundary["decision_epoch"], "d 00:00")
        self.assertEqual(boundary["planning_epoch"], "d 00:10")
        self.assertFalse(boundary["unknown_values_imputed"])
        self.assertFalse(boundary["february_soc_reset"])
        self.assertEqual(boundary["energy_2025_01_01_00_10_kwh"], E0_KWH)


if __name__ == "__main__":
    unittest.main()

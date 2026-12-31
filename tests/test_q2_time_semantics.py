"""Contract tests S1-S10 for frozen Q2 time semantics."""
from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta

from src.microgrid.time_axis import (
    BOOTSTRAP_INTERVAL,
    E0_KWH,
    Q2R_COMMITTED_SLOTS,
    Q2R_HORIZON_SLOTS,
    SLOTS_PER_DAY,
    SYSTEM_START,
    assert_soc_chain,
    calendar_four_hour_contributions,
    canonical_bootstrap_record,
    daily_plan_may_use_observation,
    decision_epoch,
    decision_may_use_observation,
    february_soc_must_carry_from_january,
    first_actual_of_planning_row,
    observation_available_at,
    planning_epoch,
    planning_slot,
    planning_window_144,
    power_to_energy_kwh,
    q2r_committed_window,
    q2r_horizon_288,
    q2r_lookahead_window,
    result2_plan_slot,
    tariff_interval_for_label,
    unique_bootstrap_intervals,
    zoh_interval_for_sample,
)


class Q2TimeSemanticsTests(unittest.TestCase):
    def test_s1_initial_state(self):
        self.assertEqual(SYSTEM_START, datetime(2025, 1, 1, 0, 0))
        self.assertEqual(E0_KWH, 6000.0)
        record = canonical_bootstrap_record()
        self.assertEqual(record.energy_before_kwh, 6000.0)

    def test_s2_unique_bootstrap(self):
        intervals = unique_bootstrap_intervals()
        self.assertEqual(len(intervals), 1)
        self.assertEqual(intervals[0], BOOTSTRAP_INTERVAL)
        self.assertEqual(BOOTSTRAP_INTERVAL.start, datetime(2025, 1, 1, 0, 0))
        self.assertEqual(BOOTSTRAP_INTERVAL.end, datetime(2025, 1, 1, 0, 10))
        record = canonical_bootstrap_record()
        self.assertFalse(record.uses_observation_at_0010)

    def test_s3_observation_causality(self):
        obs = datetime(2025, 1, 1, 0, 10)
        self.assertEqual(observation_available_at(obs), obs)
        self.assertFalse(decision_may_use_observation(datetime(2025, 1, 1, 0, 0), obs))
        self.assertFalse(daily_plan_may_use_observation(date(2025, 1, 1), obs))
        self.assertEqual(decision_epoch(date(2025, 2, 1)), datetime(2025, 2, 1, 0, 0))
        self.assertEqual(first_actual_of_planning_row(date(2025, 2, 1)), datetime(2025, 2, 1, 0, 10))
        self.assertFalse(
            daily_plan_may_use_observation(date(2025, 2, 1), datetime(2025, 2, 1, 0, 10))
        )
        self.assertTrue(decision_may_use_observation(obs, obs))
        self.assertTrue(decision_may_use_observation(datetime(2025, 1, 1, 0, 20), obs))
        self.assertFalse(
            decision_may_use_observation(planning_epoch(date(2025, 2, 1)), datetime(2025, 2, 1, 0, 20))
        )

    def test_s4_sample_to_interval_mapping(self):
        mapped = zoh_interval_for_sample(datetime(2025, 1, 1, 0, 10))
        self.assertEqual(mapped.start, datetime(2025, 1, 1, 0, 10))
        self.assertEqual(mapped.end, datetime(2025, 1, 1, 0, 20))
        later = zoh_interval_for_sample(datetime(2025, 2, 2, 0, 0))
        self.assertEqual(later.start, datetime(2025, 2, 2, 0, 0))
        self.assertEqual(later.end, datetime(2025, 2, 2, 0, 10))
        with self.assertRaises(ValueError):
            zoh_interval_for_sample(datetime(2025, 1, 1, 0, 0))

    def test_s5_energy_conversion(self):
        self.assertEqual(power_to_energy_kwh(6.0), 1.0)
        self.assertAlmostEqual(power_to_energy_kwh(5000.0), 5000.0 / 6.0, places=12)

    def test_s6_soc_continuity(self):
        assert_soc_chain(8500.0, 8500.0)
        with self.assertRaises(AssertionError):
            assert_soc_chain(8500.0, 6000.0)

    def test_s7_daily_planning_window(self):
        day = date(2025, 2, 1)
        self.assertEqual(planning_epoch(day), datetime(2025, 2, 1, 0, 10))
        self.assertEqual(decision_epoch(day), datetime(2025, 2, 1, 0, 0))
        self.assertEqual(first_actual_of_planning_row(day), datetime(2025, 2, 1, 0, 10))
        window = planning_window_144(day)
        self.assertEqual(window.start, datetime(2025, 2, 1, 0, 10))
        self.assertEqual(window.end, datetime(2025, 2, 2, 0, 10))
        first = planning_slot(day, 1)
        last = planning_slot(day, 144)
        self.assertEqual(first.start, datetime(2025, 2, 1, 0, 10))
        self.assertEqual(last.end, datetime(2025, 2, 2, 0, 10))
        self.assertEqual(SLOTS_PER_DAY, 144)
        cursor = window.start
        for index in range(1, 145):
            slot = planning_slot(day, index)
            self.assertEqual(slot.start, cursor)
            self.assertEqual(slot.end, cursor + timedelta(minutes=10))
            cursor = slot.end
        self.assertEqual(cursor, window.end)

    def test_s8_result2_first_last_slot(self):
        day = date(2025, 2, 1)
        first = result2_plan_slot(day, 1)
        last = result2_plan_slot(day, 144)
        self.assertEqual(first.start, datetime(2025, 2, 1, 0, 10))
        self.assertEqual(first.end, datetime(2025, 2, 1, 0, 20))
        self.assertEqual(last.start, datetime(2025, 2, 2, 0, 0))
        self.assertEqual(last.end, datetime(2025, 2, 2, 0, 10))
        next_first = result2_plan_slot(date(2025, 2, 2), 1)
        self.assertEqual(last.end, next_first.start)

    def test_s9_january_continuity_no_feb_reset(self):
        self.assertTrue(february_soc_must_carry_from_january())
        self.assertNotEqual(planning_epoch(date(2025, 2, 1)), SYSTEM_START)

    def test_s10_q2r_48h_alignment(self):
        day = date(2025, 2, 1)
        horizon = q2r_horizon_288(day)
        committed = q2r_committed_window(day)
        lookahead = q2r_lookahead_window(day)
        self.assertEqual(horizon.start, datetime(2025, 2, 1, 0, 10))
        self.assertEqual(horizon.end, datetime(2025, 2, 3, 0, 10))
        self.assertEqual(committed.end, datetime(2025, 2, 2, 0, 10))
        self.assertEqual(lookahead.start, committed.end)
        self.assertEqual(lookahead.end, horizon.end)
        self.assertEqual(Q2R_HORIZON_SLOTS, 288)
        self.assertEqual(Q2R_COMMITTED_SLOTS, 144)

    def test_civil_four_hour_blocks_exclude_slot_143_from_evening(self):
        self.assertEqual(calendar_four_hour_contributions(0)[0], (-1, 143))
        self.assertEqual(calendar_four_hour_contributions(0)[-1], (0, 22))
        self.assertEqual(len(calendar_four_hour_contributions(0)), 24)
        self.assertEqual(calendar_four_hour_contributions(5)[0], (0, 119))
        self.assertEqual(calendar_four_hour_contributions(5)[-1], (0, 142))
        self.assertEqual(len(calendar_four_hour_contributions(5)), 24)

    def test_tariff_is_not_an_observation_reveal(self):
        label = datetime(2025, 2, 1, 0, 10)
        tariff = tariff_interval_for_label(label)
        self.assertEqual(tariff.start, label)
        self.assertEqual(tariff.end, datetime(2025, 2, 1, 0, 20))
        self.assertTrue(decision_may_use_observation(datetime(2025, 1, 1, 0, 0), datetime(2025, 1, 1, 0, 0)))


if __name__ == "__main__":
    unittest.main()

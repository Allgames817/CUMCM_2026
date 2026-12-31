"""Contract tests T1-T8: Q3 inherits the Q2 00:00/00:10 clock."""
from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta

from src.microgrid.time_axis import (
    BOOTSTRAP_INTERVAL,
    E0_KWH,
    Q3_CIVIL_ISSUE_SLOTS_0BASED,
    Q3_RELEASE_HOURS,
    S3_LEAD_HOURS,
    SYSTEM_START,
    TIME_AXIS_ID,
    canonical_bootstrap_record,
    february_soc_must_carry_from_january,
    jan1_is_unique_bootstrap_not_all_day_hold,
    planning_epoch,
    planning_slot,
    planning_window_144,
    q2_q3_share_january_and_february_state,
    daily_plan_may_use_observation,
    decision_epoch,
    first_actual_of_planning_row,
    q3_midnight_forecast_available_at_decision_epoch,
    q3_midnight_forecast_available_at_planning_epoch,
    q3_must_not_reuse_civil_issue_slots,
    q3_remaining_window,
    q3_release_time,
    q3_s3_valid_at,
    q3_update_first_slot_0based,
    q3_update_first_slot_1based,
    unique_bootstrap_intervals,
)


class Q3TimeSemanticsTests(unittest.TestCase):
    def test_t1_shared_initial_state(self):
        self.assertEqual(SYSTEM_START, datetime(2025, 1, 1, 0, 0))
        self.assertEqual(E0_KWH, 6000.0)
        self.assertEqual(canonical_bootstrap_record().energy_before_kwh, 6000.0)
        self.assertTrue(q2_q3_share_january_and_february_state())

    def test_t2_unique_bootstrap_not_all_day(self):
        self.assertTrue(jan1_is_unique_bootstrap_not_all_day_hold())
        self.assertEqual(unique_bootstrap_intervals(), (BOOTSTRAP_INTERVAL,))
        self.assertEqual(BOOTSTRAP_INTERVAL.end, datetime(2025, 1, 1, 0, 10))
        first = planning_slot(date(2025, 1, 1), 1)
        self.assertEqual(first.start, datetime(2025, 1, 1, 0, 10))
        self.assertEqual(first.end, datetime(2025, 1, 1, 0, 20))

    def test_t3_shared_february_clock(self):
        self.assertTrue(february_soc_must_carry_from_january())
        self.assertEqual(planning_epoch(date(2025, 2, 1)), datetime(2025, 2, 1, 0, 10))
        window = planning_window_144(date(2025, 2, 1))
        self.assertEqual(window.start, datetime(2025, 2, 1, 0, 10))
        self.assertEqual(window.end, datetime(2025, 2, 2, 0, 10))

    def test_t4_s3_leads_are_clock_hour_points(self):
        self.assertEqual(S3_LEAD_HOURS, tuple(range(1, 25)))
        self.assertEqual(
            q3_s3_valid_at(date(2025, 1, 1), 0, 1),
            datetime(2025, 1, 1, 1, 0),
        )
        self.assertEqual(
            q3_s3_valid_at(date(2025, 1, 1), 0, 24),
            datetime(2025, 1, 2, 0, 0),
        )
        self.assertEqual(
            q3_s3_valid_at(date(2025, 2, 1), 6, 1),
            datetime(2025, 2, 1, 7, 0),
        )
        with self.assertRaises(ValueError):
            q3_s3_valid_at(date(2025, 1, 1), 0, 0)

    def test_t5_midnight_forecast_at_decision_epoch(self):
        day = date(2025, 2, 1)
        self.assertEqual(q3_release_time(day, 0), datetime(2025, 2, 1, 0, 0))
        self.assertEqual(decision_epoch(day), datetime(2025, 2, 1, 0, 0))
        self.assertTrue(q3_midnight_forecast_available_at_decision_epoch(day))
        self.assertTrue(q3_midnight_forecast_available_at_planning_epoch(day))
        self.assertFalse(
            daily_plan_may_use_observation(day, datetime(2025, 2, 1, 0, 10))
        )

    def test_t6_remaining_slots_at_intraday_releases(self):
        day = date(2025, 2, 1)
        expected = {
            0: datetime(2025, 2, 1, 0, 10),
            6: datetime(2025, 2, 1, 6, 0),
            12: datetime(2025, 2, 1, 12, 0),
            18: datetime(2025, 2, 1, 18, 0),
        }
        for hour in Q3_RELEASE_HOURS:
            first = q3_update_first_slot_1based(hour)
            slot = planning_slot(day, first)
            self.assertEqual(slot.start, expected[hour], msg=hour)
            remaining = q3_remaining_window(day, hour)
            self.assertEqual(remaining.start, expected[hour])
            self.assertEqual(remaining.end, datetime(2025, 2, 2, 0, 10))

    def test_t7_civil_issue_slot_reuse_forbidden(self):
        self.assertEqual(TIME_AXIS_ID, "planning_row_0010")
        self.assertEqual(Q3_CIVIL_ISSUE_SLOTS_0BASED, (0, 36, 72, 108))
        self.assertTrue(q3_must_not_reuse_civil_issue_slots())
        self.assertEqual(q3_update_first_slot_0based(6), 35)
        self.assertEqual(planning_slot(date(2025, 2, 1), 37).start, datetime(2025, 2, 1, 6, 10))
        from src.microgrid.time_axis import (
            q3_approved_issue_slots_0based,
            q3_issue_clock_label,
            q3_s3_release_index,
        )
        self.assertEqual(q3_approved_issue_slots_0based(TIME_AXIS_ID), (0, 35, 71, 107))
        self.assertEqual(q3_issue_clock_label(35, TIME_AXIS_ID), "T06:00:00")
        self.assertEqual(q3_s3_release_index(35, TIME_AXIS_ID), 1)
        self.assertEqual(q3_s3_release_index(36, "civil_midnight"), 1)

    def test_t8_jan1_plan_at_0000_actual_at_0010(self):
        jan1 = date(2025, 1, 1)
        self.assertEqual(decision_epoch(jan1), datetime(2025, 1, 1, 0, 0))
        self.assertEqual(first_actual_of_planning_row(jan1), datetime(2025, 1, 1, 0, 10))
        self.assertEqual(planning_epoch(jan1), datetime(2025, 1, 1, 0, 10))
        self.assertEqual(BOOTSTRAP_INTERVAL.end, first_actual_of_planning_row(jan1))
        self.assertFalse(
            daily_plan_may_use_observation(jan1, datetime(2025, 1, 1, 0, 10))
        )
        self.assertEqual(
            planning_window_144(jan1).end,
            datetime(2025, 1, 2, 0, 10),
        )
        self.assertEqual(
            planning_slot(jan1, 144).start + timedelta(minutes=10),
            first_actual_of_planning_row(date(2025, 1, 2)),
        )


if __name__ == "__main__":
    unittest.main()

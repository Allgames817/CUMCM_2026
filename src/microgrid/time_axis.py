"""Shared annual time-semantics contract for Q2/Q3/Q4.

This module encodes timestamps, observation availability, ZOH intervals,
SOC timing, planning windows, the unique January 1 bootstrap, and official
plan-sheet mapping. Q3/Q4 inherit the same clock; they must not redefine
Jan 1 initialization or Feb 1 SOC. Production Q2 replay uses
TIME_AXIS_ID = planning_row_0010. Q3 overlay functions live in this same
module so Q3 cannot grow a private civil-midnight axis.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Final

SYSTEM_START: Final[datetime] = datetime(2025, 1, 1, 0, 0)
E0_KWH: Final[float] = 6000.0
DELTA_T: Final[timedelta] = timedelta(minutes=10)
DELTA_T_H: Final[float] = 1.0 / 6.0
SLOTS_PER_DAY: Final[int] = 144
Q2R_HORIZON_SLOTS: Final[int] = 288
Q2R_COMMITTED_SLOTS: Final[int] = 144
RESULT2_EXPORT_START: Final[date] = date(2025, 2, 1)
RESULT2_EXPORT_END: Final[date] = date(2025, 12, 31)
BOOTSTRAP_START: Final[datetime] = SYSTEM_START
BOOTSTRAP_END: Final[datetime] = datetime(2025, 1, 1, 0, 10)
SOC_TOLERANCE_KWH: Final[float] = 1e-5
BOOTSTRAP_DECISION_RULE_ID: Final[str] = "M-002_COLD_START_IDLE_HOLD"
BOOTSTRAP_SETTLEMENT_RULE_ID: Final[str] = "NO_IMPUTED_LOAD_PV_OR_PURCHASE"


@dataclass(frozen=True)
class Interval:
    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        if self.end <= self.start:
            raise ValueError("interval end must be strictly after start")

    @property
    def duration(self) -> timedelta:
        return self.end - self.start


BOOTSTRAP_INTERVAL: Final[Interval] = Interval(BOOTSTRAP_START, BOOTSTRAP_END)


@dataclass(frozen=True)
class BootstrapRecord:
    interval: Interval
    energy_before_kwh: float
    decision_rule_id: str
    settlement_rule_id: str
    energy_after_kwh: float
    uses_observation_at_0010: bool = False

    def __post_init__(self) -> None:
        if self.interval != BOOTSTRAP_INTERVAL:
            raise ValueError("bootstrap record must use the unique Jan-1 00:00-00:10 interval")
        if self.uses_observation_at_0010:
            raise ValueError("bootstrap must not use the 00:10 actual observation")
        if abs(self.energy_before_kwh - E0_KWH) > SOC_TOLERANCE_KWH:
            raise ValueError("bootstrap E_before must equal 6000 kWh")


def observation_available_at(obs_time: datetime) -> datetime:
    """An actual sample labelled t becomes available exactly at t."""
    return obs_time


def decision_may_use_observation(decision_time: datetime, obs_time: datetime) -> bool:
    """Observation at t may affect decisions at t or later, never strictly before t."""
    return obs_time <= decision_time


def zoh_interval_for_sample(sample_time: datetime) -> Interval:
    """After the first observation exists, P(t) represents [t, t+10 min)."""
    if sample_time < BOOTSTRAP_END:
        raise ValueError("ZOH mapping does not apply inside the bootstrap interval")
    return Interval(sample_time, sample_time + DELTA_T)


def tariff_interval_for_label(label_time: datetime) -> Interval:
    """Fixed known tariff p(t) applies to [t, t+10 min). Not an observation reveal."""
    return Interval(label_time, label_time + DELTA_T)


def decision_epoch(day: date) -> datetime:
    """Civil 00:00: the daily ordinary-purchase plan is formed here.

    This is the decision clock. It is not the first actual sample of row d.
    """
    return datetime.combine(day, time(0, 0))


def first_actual_of_planning_row(day: date) -> datetime:
    """First actual load/PV sample of committed row d, at 00:10."""
    return datetime.combine(day, time(0, 10))


def planning_epoch(day: date) -> datetime:
    """Start of the committed 144-slot window [d 00:10, d+1 00:10).

    Geometry helper only. The daily plan itself is formed at decision_epoch.
    """
    return first_actual_of_planning_row(day)


def daily_plan_may_use_observation(day: date, obs_time: datetime) -> bool:
    """The 00:00 plan cannot use the 00:10 actual of the same row."""
    return decision_may_use_observation(decision_epoch(day), obs_time)


def planning_window_144(day: date) -> Interval:
    epoch = planning_epoch(day)
    return Interval(epoch, epoch + timedelta(days=1))


def planning_slot(day: date, slot_index_1based: int) -> Interval:
    if not 1 <= slot_index_1based <= SLOTS_PER_DAY:
        raise ValueError("planning slot index must be 1..144")
    start = planning_epoch(day) + DELTA_T * (slot_index_1based - 1)
    return Interval(start, start + DELTA_T)


def q2r_horizon_288(day: date) -> Interval:
    epoch = planning_epoch(day)
    return Interval(epoch, epoch + timedelta(days=2))


def q2r_committed_window(day: date) -> Interval:
    return planning_window_144(day)


def q2r_lookahead_window(day: date) -> Interval:
    start = planning_epoch(day) + timedelta(days=1)
    return Interval(start, start + timedelta(days=1))


def result2_plan_slot(day: date, slot_index_1based: int) -> Interval:
    """Official 计划购电量 column k for row date d."""
    return planning_slot(day, slot_index_1based)


def power_to_energy_kwh(power_kw: float) -> float:
    return float(power_kw) * DELTA_T_H


def assert_soc_chain(energy_after_kwh: float, next_energy_before_kwh: float) -> None:
    if abs(energy_after_kwh - next_energy_before_kwh) > SOC_TOLERANCE_KWH:
        raise AssertionError("SOC chain broken: E_after(k) must equal E_before(k+1)")


def unique_bootstrap_intervals() -> tuple[Interval, ...]:
    return (BOOTSTRAP_INTERVAL,)


TIME_AXIS_ID: Final[str] = "planning_row_0010"
CIVIL_TIME_AXIS_ID: Final[str] = "civil_midnight"
Q3_RELEASE_HOURS: Final[tuple[int, ...]] = (0, 6, 12, 18)
S3_LEAD_HOURS: Final[tuple[int, ...]] = tuple(range(1, 25))
# Civil-midnight 0-based issue slots. Illegal on planning_row_0010.
Q3_CIVIL_ISSUE_SLOTS_0BASED: Final[tuple[int, ...]] = (0, 36, 72, 108)
# planning_row_0010 0-based remaining starts at 00:00/06:00/12:00/18:00.
Q3_PLANNING_ROW_ISSUE_SLOTS_0BASED: Final[tuple[int, ...]] = (0, 35, 71, 107)


def february_soc_must_carry_from_january() -> bool:
    """Hard rule: E(Feb 1 00:10) is January's actual carry, never a forced 6000 reset."""
    return True


def q2_q3_share_january_and_february_state() -> bool:
    """Q3 must use the same Jan 1 bootstrap and Feb 1 SOC clock as Q2."""
    return february_soc_must_carry_from_january() and unique_bootstrap_intervals() == (BOOTSTRAP_INTERVAL,)


def q3_release_time(day: date, release_hour: int) -> datetime:
    """Official S3 issue clock. Distinct from the daily planning epoch."""
    if release_hour not in Q3_RELEASE_HOURS:
        raise ValueError("Q3 release hour must be 0, 6, 12 or 18")
    return datetime.combine(day, time(release_hour, 0))


def q3_s3_valid_at(day: date, release_hour: int, lead_hours: int) -> datetime:
    """Lead h is the future clock-hour point issued_at + h hours.

    This is the FACT mapping already stored in time_mapping_forecast.csv.
    It does not decide interpolation; interpolation is the method overlay.
    """
    if lead_hours not in S3_LEAD_HOURS:
        raise ValueError("S3 lead hours must be 1..24")
    return q3_release_time(day, release_hour) + timedelta(hours=lead_hours)


def q3_midnight_forecast_available_at_decision_epoch(day: date) -> bool:
    """The d 00:00 S3 release is issued at the same clock as the daily plan."""
    return q3_release_time(day, 0) == decision_epoch(day)


def q3_midnight_forecast_available_at_planning_epoch(day: date) -> bool:
    """Kept for compatibility: 00:00 forecast exists before 00:10 actuals."""
    return q3_release_time(day, 0) < first_actual_of_planning_row(day)


def q3_update_first_slot_1based(release_hour: int) -> int:
    """First remaining 1-based planning-row slot at or after the release clock.

    Release 0 does not rewrite [d 00:00, d 00:10); that interval belongs to the
    previous planning row, or to the unique Jan 1 bootstrap. The committed
    row-d plan still starts at slot 1 = [d 00:10, d 00:20).
    Releases 6/12/18 start at the slot whose left endpoint equals d HH:00.
    """
    if release_hour not in Q3_RELEASE_HOURS:
        raise ValueError("Q3 release hour must be 0, 6, 12 or 18")
    if release_hour == 0:
        return 1
    return 6 * release_hour


def q3_update_first_slot_0based(release_hour: int) -> int:
    return q3_update_first_slot_1based(release_hour) - 1


def is_planning_row_axis(time_axis_id: str) -> bool:
    return time_axis_id == TIME_AXIS_ID


def q3_approved_issue_slots_0based(time_axis_id: str = TIME_AXIS_ID) -> tuple[int, ...]:
    if is_planning_row_axis(time_axis_id):
        return Q3_PLANNING_ROW_ISSUE_SLOTS_0BASED
    return Q3_CIVIL_ISSUE_SLOTS_0BASED


def q3_release_hour_from_issue_slot(issue_slot: int, time_axis_id: str = TIME_AXIS_ID) -> int:
    slots = q3_approved_issue_slots_0based(time_axis_id)
    if issue_slot not in slots:
        raise ValueError("issue slot is not an approved publication boundary")
    return Q3_RELEASE_HOURS[slots.index(issue_slot)]


def q3_s3_release_index(issue_slot: int, time_axis_id: str = TIME_AXIS_ID) -> int:
    return Q3_RELEASE_HOURS.index(q3_release_hour_from_issue_slot(issue_slot, time_axis_id))


def q3_issue_clock_label(issue_slot: int, time_axis_id: str = TIME_AXIS_ID) -> str:
    hour = q3_release_hour_from_issue_slot(issue_slot, time_axis_id)
    return f"T{hour:02}:00:00"


def last_completed_pv_anchor_index(
    day_index: int, issue_slot: int, time_axis_id: str = TIME_AXIS_ID
) -> tuple[int, int] | None:
    """Return (source_day, slot) of the last completed 10-min PV sample, if any.

    The contemporaneous sample at the issue clock is execution feedback, not the
    0-hour interpolation anchor.
    """
    if is_planning_row_axis(time_axis_id):
        if issue_slot == 0:
            if day_index <= 0:
                return None
            return day_index - 1, SLOTS_PER_DAY - 2  # [d-1 23:50, d 00:00)
        return day_index, issue_slot - 1
    if issue_slot:
        return day_index, issue_slot - 1
    if day_index <= 0:
        return None
    return day_index - 1, SLOTS_PER_DAY - 1


def q3_remaining_slot_indices_1based(release_hour: int) -> tuple[int, ...]:
    first = q3_update_first_slot_1based(release_hour)
    return tuple(range(first, SLOTS_PER_DAY + 1))


def q3_remaining_window(day: date, release_hour: int) -> Interval:
    """Remaining committed physical window inside planning row d."""
    first = q3_update_first_slot_1based(release_hour)
    return Interval(planning_slot(day, first).start, planning_window_144(day).end)


def q3_must_not_reuse_civil_issue_slots(time_axis_id: str = TIME_AXIS_ID) -> bool:
    """planning_row_0010 0-based (0, 36, 72, 108) are 00:10/06:10/12:10/18:10."""
    if time_axis_id != TIME_AXIS_ID:
        return False
    six = zoh_interval_for_sample(datetime(2025, 2, 1, 6, 0))
    twelve = zoh_interval_for_sample(datetime(2025, 2, 1, 12, 0))
    eighteen = zoh_interval_for_sample(datetime(2025, 2, 1, 18, 0))
    if six.start != datetime(2025, 2, 1, 6, 0):
        return False
    civil_six = planning_slot(date(2025, 2, 1), 37)  # 0-based 36 + 1
    return (
        civil_six.start == datetime(2025, 2, 1, 6, 10)
        and twelve.start == datetime(2025, 2, 1, 12, 0)
        and eighteen.start == datetime(2025, 2, 1, 18, 0)
        and q3_update_first_slot_0based(6) == 35
        and q3_update_first_slot_0based(12) == 71
        and q3_update_first_slot_0based(18) == 107
    )


def jan1_is_unique_bootstrap_not_all_day_hold() -> bool:
    """Jan 1 cold start is only [00:00, 00:10). Later Jan 1 slots are ordinary."""
    return unique_bootstrap_intervals() == (BOOTSTRAP_INTERVAL,)


def canonical_bootstrap_record(*, energy_after_kwh: float = E0_KWH) -> BootstrapRecord:
    return BootstrapRecord(
        interval=BOOTSTRAP_INTERVAL,
        energy_before_kwh=E0_KWH,
        decision_rule_id=BOOTSTRAP_DECISION_RULE_ID,
        settlement_rule_id=BOOTSTRAP_SETTLEMENT_RULE_ID,
        energy_after_kwh=energy_after_kwh,
        uses_observation_at_0010=False,
    )


def interval_clock_label(interval: Interval, row_date: date) -> tuple[str, str]:
    def fmt(moment: datetime) -> str:
        suffix = "+1" if moment.date() > row_date else ""
        return f"{moment.hour:02}:{moment.minute:02}{suffix}"
    return fmt(interval.start), fmt(interval.end)


def calendar_four_hour_contributions(block: int) -> tuple[tuple[int, int], ...]:
    """Map civil 4-hour block 0..5 on calendar date d to (row_offset, slot).

    row_offset 0 is planning row d; -1 is the previous planning row.
    Block 0 includes the previous row's last slot [d 00:00, d 00:10).
    """
    if not 0 <= block <= 5:
        raise ValueError("civil four-hour block must be 0..5")
    if block == 0:
        return ((-1, 143), *[(0, index) for index in range(23)])
    begin = 23 + (block - 1) * 24
    return tuple((0, index) for index in range(begin, begin + 24))

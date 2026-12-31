"""Validate source dates, ordered labels and 24-hour forecast releases."""
from datetime import date, datetime, time, timedelta
import re

from openpyxl.utils import get_column_letter

RELEASES = (0, 6, 12, 18)
START = date(2025, 1, 1)
END = date(2025, 12, 31)
ACTUAL_END = datetime(2026, 1, 1)


def parse_date(value):
    if isinstance(value, datetime):
        if value.time() != time(0):
            raise ValueError(f"date contains non-midnight time: {value}")
        return value.date()
    if isinstance(value, date):
        return value
    match = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", str(value).strip())
    if not match:
        raise ValueError(f"unrecognized date: {value!r}")
    return date(*map(int, match.groups()))


def endpoint_minutes(value):
    """Accept explicit +1; never map bare 00:00 to tomorrow silently."""
    if isinstance(value, time):
        if value.second or value.microsecond:
            raise ValueError(f"non-minute time {value}")
        return value.hour * 60 + value.minute
    match = re.fullmatch(r"(\d{1,2}):(\d{1,2})(?:\+([01]))?", str(value).strip())
    if not match:
        raise ValueError(f"unrecognized endpoint: {value!r}")
    hour, minute, offset = int(match[1]), int(match[2]), int(match[3] or 0)
    if minute >= 60 or hour > 24 or (hour == 24 and minute):
        raise ValueError(f"invalid endpoint: {value!r}")
    return hour * 60 + minute + offset * 1440


def validate_endpoints(labels):
    minutes = [endpoint_minutes(x) for x in labels]
    if minutes != list(range(10, 1441, 10)):
        raise ValueError("expected exactly 144 ordered endpoint labels 00:10 through 24:00")
    return minutes


def slot_interval(day, slot):
    if not 1 <= slot <= 144:
        raise ValueError(f"slot outside 1..144: {slot}")
    origin = datetime.combine(day, time(0))
    return origin + timedelta(minutes=10 * (slot - 1)), origin + timedelta(minutes=10 * slot)


def validate_dates(values, expected_start=START, expected_end=END):
    days = [parse_date(x) for x in values]
    if len(days) != len(set(days)):
        raise ValueError("duplicate date key")
    expected = [expected_start + timedelta(days=k) for k in range((expected_end - expected_start).days + 1)]
    if days != expected:
        raise ValueError("date range, order or daily continuity does not match contract")
    return days


def assert_unique_forecast_keys(records):
    seen = set()
    for row in records:
        key = (row["issued_at"], row["lead_hours"])
        if key in seen:
            raise ValueError(f"duplicate forecast issue+lead key: {key}")
        seen.add(key)


def forecast_records(rows, source="S3", expected_start=START, expected_end=END):
    """Validate each four-row group before inheriting its displayed date in memory."""
    if not rows or len(rows) % 4:
        raise ValueError("forecast rows must be complete groups of four")
    records, days, blank_count = [], [], 0
    for base in range(0, len(rows), 4):
        group = rows[base:base + 4]
        if group[0][0] in (None, ""):
            raise ValueError(f"forecast group at Excel row {base + 2} has no date anchor")
        day = parse_date(group[0][0])
        days.append(day)
        # No generic forward fill: release order and all date cells must first agree.
        for offset, row in enumerate(group):
            if len(row) != 26:
                raise ValueError(f"forecast row {base + offset + 2} must contain 26 columns")
            if row[0] in (None, ""):
                blank_count += 1
            elif parse_date(row[0]) != day:
                raise ValueError("forecast date changes inside a four-release group")
            minute = endpoint_minutes(row[1])
            if minute != RELEASES[offset] * 60:
                raise ValueError("forecast release order must be 00,06,12,18 within each group")
        for offset, row in enumerate(group):
            issued = datetime.combine(day, time(RELEASES[offset]))
            for lead, value in enumerate(row[2:], 1):
                valid = issued + timedelta(hours=lead)
                records.append({"source_id": source, "sheet": "Sheet1",
                                "coordinate": f"{get_column_letter(lead + 2)}{base + offset + 2}",
                                "date_coordinate": f"A{base + offset + 2}",
                                "date_anchor_coordinate": f"A{base + 2}",
                                "date_inherited": row[0] in (None, ""),
                                "issued_at": issued.isoformat(), "release_hour": RELEASES[offset],
                                "lead_hours": lead, "valid_at": valid.isoformat(),
                                "target_beyond_actual_end": valid > ACTUAL_END, "value": value})
    validate_dates(days, expected_start, expected_end)
    assert_unique_forecast_keys(records)
    return records, days, blank_count

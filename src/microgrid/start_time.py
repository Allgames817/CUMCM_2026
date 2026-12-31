"""Start-label mapping only; missing boundary values are never imputed here.

The source row contains 00:10,...,24:00 *starts*. Calendar aggregation is a
different axis: its midnight slot comes from the previous source row.
"""
from datetime import datetime, time, timedelta

import numpy as np


def source_interval(day, index):
    if not 0 <= index < 144:
        raise ValueError('source index must be in 0..143')
    start = datetime.combine(day, time()) + timedelta(minutes=10 * (index + 1))
    return start, start + timedelta(minutes=10)


def source_index(hour, minute=0):
    """Index for a start time within the source row; midnight needs prior row."""
    if not (0 <= hour <= 24 and 0 <= minute < 60 and minute % 10 == 0):
        raise ValueError('invalid ten-minute start')
    total = hour * 60 + minute
    if not 10 <= total <= 1440:
        raise ValueError('midnight belongs to the previous source row')
    return total // 10 - 1


def calendar_rows(values):
    """Return calendar days and a separate last spill slot; first cell UNKNOWN.

    NaN explicitly denotes absent 1 January midnight data, never a physical
    zero. Consumers must resolve that boundary before using a full-day model.
    """
    values = np.asarray(values, dtype=float)
    if values.ndim != 2 or values.shape[1] != 144 or not len(values):
        raise ValueError('expected nonempty days x 144 source values')
    if not np.isfinite(values).all():
        raise ValueError('source values must be finite')
    result = np.full_like(values, np.nan)
    result[:, 1:] = values[:, :-1]
    result[1:, 0] = values[:-1, -1]
    return result, values[-1, -1].copy()

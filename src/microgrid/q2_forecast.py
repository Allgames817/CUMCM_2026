"""Causal, immutable point-forecast policies for the controlled Q2 experiment."""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np


V1_7D_SAME_SLOT = "v1_7d_same_slot"
V2_WEEKDAY4W_LOAD_PV7D = "v2_weekday4w_load_pv7d"
FORECAST_POLICIES = (V1_7D_SAME_SLOT, V2_WEEKDAY4W_LOAD_PV7D)
V2_WEEKLY_LAGS = (7, 14, 21, 28)
V2_WEEKLY_WEIGHTS = np.asarray((0.4, 0.3, 0.2, 0.1), dtype=float)


def _target_date(issue_date: str, target_offset: int) -> str:
    return (date.fromisoformat(str(issue_date)) + timedelta(days=target_offset)).isoformat()


def issue_point_forecast(view: dict, policy: str, *, target_offset: int = 0) -> dict:
    """Issue one 144-slot Q2 forecast from complete days before issue midnight."""
    if policy not in FORECAST_POLICIES:
        raise ValueError(f"Unknown forecast policy: {policy}")
    if target_offset not in (0, 1):
        raise ValueError("Only current-day and next-day forecasts are supported")

    history_load = np.asarray(view["history_load"], dtype=float)
    history_pv = np.asarray(view["history_pv"], dtype=float)
    history_indices = np.asarray(view["history_day_indices"], dtype=int)
    history_dates = np.asarray(view["history_dates"], dtype=str)
    if history_load.shape != history_pv.shape or history_load.shape != (len(history_indices), 144):
        raise ValueError("Invalid Q2 forecast history")
    if len(history_dates) != len(history_indices):
        raise ValueError("History date/index lengths differ")
    if np.any(history_indices >= int(view["issue_day_index"])):
        raise ValueError("Forecast history contains data unavailable at issue midnight")

    target_index = int(view["issue_day_index"]) + target_offset
    target_date = _target_date(str(view["issue_date"]), target_offset)
    recent_positions = np.arange(max(0, len(history_indices) - 7), len(history_indices))
    recent_dates = history_dates[recent_positions].tolist()

    if len(history_indices) == 0:
        load_hat = np.zeros(144)
        pv_hat = np.zeros(144)
        load_dates: list[str] = []
        pv_dates: list[str] = []
        fallback_mode = "existing_common_no_history_sentinel"
        same_weekday_count = 0
        normalized_weights: list[float] = []
    else:
        pv_hat = history_pv[recent_positions].mean(axis=0)
        pv_dates = recent_dates
        if policy == V1_7D_SAME_SLOT:
            load_hat = history_load[recent_positions].mean(axis=0)
            load_dates = recent_dates
            fallback_mode = "recent_7_complete_days_same_slot_mean"
            same_weekday_count = 0
            normalized_weights = []
        else:
            index_to_position = {
                int(day_index): position for position, day_index in enumerate(history_indices)
            }
            selected = [
                (lag_position, index_to_position[target_index - lag])
                for lag_position, lag in enumerate(V2_WEEKLY_LAGS)
                if target_index - lag in index_to_position
            ]
            same_weekday_count = len(selected)
            if selected:
                raw_weights = np.asarray(
                    [V2_WEEKLY_WEIGHTS[lag_position] for lag_position, _ in selected],
                    dtype=float,
                )
                weights = raw_weights / raw_weights.sum()
                positions = [position for _, position in selected]
                load_hat = np.average(history_load[positions], axis=0, weights=weights)
                load_dates = history_dates[positions].tolist()
                normalized_weights = weights.tolist()
                fallback_mode = "same_weekday_weighted_renormalized"
            else:
                load_hat = history_load[recent_positions].mean(axis=0)
                load_dates = recent_dates
                normalized_weights = []
                fallback_mode = "recent_7_complete_days_same_slot_mean"

    return {
        "load_hat": np.asarray(load_hat, dtype=float),
        "pv_hat": np.asarray(pv_hat, dtype=float),
        "metadata": {
            "forecast_policy": policy,
            "issued_at": str(view["issue_date"]) + str(view.get("issue_clock", "T00:00:00")),
            "target_date": target_date,
            "target_offset_days": target_offset,
            "number_same_weekday_samples": same_weekday_count,
            "fallback_mode": fallback_mode,
            "load_historical_dates_used": load_dates,
            "load_normalized_weights": normalized_weights,
            "pv_historical_dates_used": pv_dates,
            "legal_information_cutoff_exclusive": str(view["issue_date"]) + str(view.get("issue_clock", "T00:00:00")),
        },
    }

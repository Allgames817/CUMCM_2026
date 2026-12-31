"""Causal and diagnostic Q4 planning-price constructors.

Decision coefficients and settlement prices are indexed separately.
Default production mode never reads an undelivered Attachment-4 slot.
``causal_s4_mean7`` remains the frozen baseline estimator.
``causal_s4_weekday4_weighted`` is an opt-in same-weekday alternative.
"""
from __future__ import annotations

import numpy as np


CAUSAL_S4_MEAN7 = "causal_s4_mean7"
CAUSAL_S4_WEEKDAY4W = "causal_s4_weekday4_weighted"
S1_PROXY = "s1_proxy"
S1_FIXED = "s1_fixed"
ORACLE_S4 = "oracle_s4"
CAUSAL_PRICE_MODES = (CAUSAL_S4_MEAN7, CAUSAL_S4_WEEKDAY4W)
PRICE_MODES = (*CAUSAL_PRICE_MODES, S1_PROXY, ORACLE_S4)
Q3_PRICE_MODES = (S1_FIXED, S1_PROXY, *CAUSAL_PRICE_MODES, ORACLE_S4)
DEFAULT_WINDOW = 7
SLOTS = 144
WEEKDAY_LAGS = (7, 14, 21, 28)
WEEKDAY_WEIGHTS = np.asarray((0.4, 0.3, 0.2, 0.1), dtype=float)
SEQUENTIAL_FROZEN_TARGET_DAYS = 3
ORACLE_ROLE = "PERFECT-PRICE ORACLE / NONCAUSAL PRICE-INFORMATION DIAGNOSTIC"


def _pythonize(value):
    if isinstance(value, dict):
        return {str(key): _pythonize(child) for key, child in value.items()}
    if isinstance(value, (list, tuple)):
        return [_pythonize(child) for child in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.floating, np.integer, np.bool_)):
        return value.item()
    return value


def _validate_history(history_prices):
    history = np.asarray(history_prices, dtype=float)
    if history.size == 0:
        return np.zeros((0, SLOTS), dtype=float)
    if history.ndim != 2 or history.shape[1] != SLOTS:
        raise ValueError("history_prices must have shape (completed_days, 144)")
    if not np.isfinite(history).all():
        raise ValueError("historical prices must be finite")
    if np.any(history <= 0):
        raise ValueError("nonpositive historical prices are outside the approved domain")
    return history


def _neutral_weight_meta(**extra):
    meta = {
        "estimator": "NO_HISTORY_NEUTRAL_WEIGHT",
        "fallback_mode": "NO_HISTORY_NEUTRAL_WEIGHT",
        "window_days": 0,
        "causal": True,
        "implementable": True,
        "notes": "unit weights only; not a claimed 1 yuan/kWh forecast",
        "number_same_weekday_samples": 0,
        "historical_dates_used": [],
        "raw_weights": [],
        "normalized_weights": [],
        "exclude_from_forecast_error": True,
    }
    meta.update(extra)
    return _pythonize(meta)


def forecast_completed_same_slot(history_prices, *, window=DEFAULT_WINDOW):
    """Same-slot arithmetic mean of already completed historical days."""
    if window < 1:
        raise ValueError("price window must be at least 1")
    history = np.asarray(history_prices, dtype=float)
    if history.size == 0:
        hat = np.ones(SLOTS, dtype=float)
        return hat, _neutral_weight_meta()
    history = _validate_history(history)
    used = history[-window:]
    return used.mean(axis=0).astype(float), _pythonize({
        "estimator": "complete_history_same_slot_mean",
        "fallback_mode": "recent_7_complete_days_same_slot_mean",
        "window_days": int(len(used)),
        "max_window_days": int(window),
        "causal": True,
        "implementable": True,
        "number_same_weekday_samples": 0,
        "historical_dates_used": [],
        "raw_weights": [],
        "normalized_weights": [],
        "exclude_from_forecast_error": False,
    })


def forecast_weekday4_weighted(
    history_prices,
    history_indices,
    target_index,
    *,
    history_dates=(),
    recent_window=DEFAULT_WINDOW,
):
    """Same-slot weekday-weighted price forecast for one planning-row target."""
    history = np.asarray(history_prices, dtype=float)
    indices = np.asarray(history_indices, dtype=int)
    dates = [str(value) for value in np.asarray(history_dates, dtype=str)] if len(history_dates) else []
    target_index = int(target_index)
    if history.size == 0 or len(indices) == 0:
        return np.ones(SLOTS, dtype=float), _neutral_weight_meta(target_index=target_index)
    history = _validate_history(history)
    if len(indices) != len(history):
        raise ValueError("history_prices and history_indices length differ")
    if dates and len(dates) != len(history):
        raise ValueError("history_dates length differs from history_prices")
    index_to_position = {int(day_index): position for position, day_index in enumerate(indices)}
    selected = []
    for lag_position, lag in enumerate(WEEKDAY_LAGS):
        hist_index = target_index - lag
        if hist_index in index_to_position:
            selected.append((lag_position, index_to_position[hist_index], hist_index, int(lag)))
    if selected:
        raw_weights = np.asarray(
            [WEEKDAY_WEIGHTS[lag_position] for lag_position, _, _, _ in selected],
            dtype=float,
        )
        weights = raw_weights / raw_weights.sum()
        positions = [position for _, position, _, _ in selected]
        hat = np.average(history[positions], axis=0, weights=weights).astype(float)
        used_dates = [dates[position] for position in positions] if dates else [
            int(hist_index) for _, _, hist_index, _ in selected
        ]
        return hat, _pythonize({
            "estimator": "weekday4_weighted_renormalized",
            "fallback_mode": "same_weekday_weighted_renormalized",
            "target_index": target_index,
            "number_same_weekday_samples": len(selected),
            "lags_days": [lag for _, _, _, lag in selected],
            "historical_indices_used": [int(hist_index) for _, _, hist_index, _ in selected],
            "historical_dates_used": used_dates,
            "raw_weights": raw_weights,
            "normalized_weights": weights,
            "causal": True,
            "implementable": True,
            "exclude_from_forecast_error": False,
        })
    used = history[-recent_window:]
    fallback_positions = list(range(len(history) - len(used), len(history)))
    used_dates = [dates[position] for position in fallback_positions] if dates else [
        int(indices[position]) for position in fallback_positions
    ]
    return used.mean(axis=0).astype(float), _pythonize({
        "estimator": "complete_history_same_slot_mean",
        "fallback_mode": "recent_7_complete_days_same_slot_mean",
        "target_index": target_index,
        "number_same_weekday_samples": 0,
        "window_days": int(len(used)),
        "max_window_days": int(recent_window),
        "historical_indices_used": [int(indices[position]) for position in fallback_positions],
        "historical_dates_used": used_dates,
        "raw_weights": [],
        "normalized_weights": [],
        "causal": True,
        "implementable": True,
        "exclude_from_forecast_error": False,
    })


def _view_history_indices(view):
    if "history_day_indices" in view:
        return np.asarray(view["history_day_indices"], dtype=int)
    issue = int(view["issue_day_index"])
    n_hist = len(np.asarray(view["history_prices"]))
    return np.arange(issue - n_hist, issue, dtype=int)


def _view_history_dates(view):
    if "history_dates" in view:
        return np.asarray(view["history_dates"], dtype=str)
    return np.asarray([], dtype=str)


def planning_price_144(view, *, scenario, price_mode=CAUSAL_S4_MEAN7):
    """Return the 144-slot planning coefficient visible at the current issue."""
    if not str(scenario).startswith("Q4"):
        hat = np.asarray(view["fixed_prices"], dtype=float).copy()
        return hat, {"estimator": "S1_fixed", "causal": True, "implementable": True}
    if price_mode == S1_PROXY:
        hat = np.asarray(view["fixed_prices"], dtype=float).copy()
        return hat, {
            "estimator": "S1_proxy_planning",
            "causal": True,
            "implementable": True,
            "settlement": "S4_actual_at_delivery",
        }
    if price_mode == ORACLE_S4:
        if "oracle_prices" not in view:
            raise ValueError("oracle mode requires an explicit current-day actual price vector")
        hat = np.asarray(view["oracle_prices"], dtype=float).copy()
        if hat.shape != (SLOTS,) or not np.isfinite(hat).all() or np.any(hat <= 0):
            raise ValueError("oracle prices must be 144 positive finite values")
        return hat, {
            "estimator": "S4_perfect_price_oracle",
            "causal": False,
            "implementable": False,
            "role": ORACLE_ROLE,
        }
    if price_mode == CAUSAL_S4_WEEKDAY4W:
        return forecast_weekday4_weighted(
            view["history_prices"],
            _view_history_indices(view),
            int(view["issue_day_index"]),
            history_dates=_view_history_dates(view),
        )
    if price_mode != CAUSAL_S4_MEAN7:
        raise ValueError(f"unsupported Q4 price mode: {price_mode}")
    return forecast_completed_same_slot(view["history_prices"])


def planning_price_288(view, *, scenario, price_mode=CAUSAL_S4_MEAN7):
    """288-slot look-ahead prices; the second day is never a future actual curve."""
    if price_mode == CAUSAL_S4_WEEKDAY4W and str(scenario).startswith("Q4"):
        current, meta0 = forecast_weekday4_weighted(
            view["history_prices"],
            _view_history_indices(view),
            int(view["issue_day_index"]),
            history_dates=_view_history_dates(view),
        )
        lookahead, meta1 = forecast_weekday4_weighted(
            view["history_prices"],
            _view_history_indices(view),
            int(view["issue_day_index"]) + 1,
            history_dates=_view_history_dates(view),
        )
        return np.concatenate((current, lookahead)), _pythonize({
            **meta0,
            "horizon_slots": 288,
            "lookahead_price": "target_weekday4_weighted_not_copied",
            "current_day": meta0,
            "lookahead_day": meta1,
        })
    first, meta = planning_price_144(view, scenario=scenario, price_mode=price_mode)
    if price_mode == ORACLE_S4:
        nxt = np.asarray(view.get("oracle_prices_next", first), dtype=float)
        if nxt.shape != (SLOTS,):
            raise ValueError("oracle next-day prices must have 144 slots")
        return np.concatenate((first, nxt)), {**meta, "horizon_slots": 288}
    return np.concatenate((first, first)), {
        **meta,
        "horizon_slots": 288,
        "lookahead_price": "repeat_same_slot_causal_forecast_frozen_at_d_00:00",
    }


def attach_oracle_prices(view, source, day):
    """Expose actual S4 rows only for the labelled noncausal diagnostic."""
    prices = np.asarray(source["prices"], dtype=float)
    view["oracle_prices"] = np.array(prices[day], dtype=float, copy=True)
    view["oracle_prices"].flags.writeable = False
    if day + 1 < len(prices):
        view["oracle_prices_next"] = np.array(prices[day + 1], dtype=float, copy=True)
        view["oracle_prices_next"].flags.writeable = False
    return view


def committed_day_hat(frozen_hat):
    """Return the issue-day 144-slot planning vector from a freeze payload."""
    if frozen_hat is None:
        return None
    hat = np.asarray(frozen_hat, dtype=float)
    if hat.ndim == 1:
        if hat.shape != (SLOTS,):
            raise ValueError("frozen 1-D p_hat must have 144 slots")
        return hat
    if hat.ndim != 2 or hat.shape[1] != SLOTS:
        raise ValueError("frozen p_hat table must have 144 columns")
    return hat[0]


def ticks_planning_prices(source, day, ticks, *, price_mode, frozen_hat):
    """Map a Q3/Q4.3 tick index array onto planning coefficients."""
    ticks = np.asarray(ticks, dtype=int)
    if price_mode in (S1_FIXED, S1_PROXY):
        return np.asarray(source["fixed_prices"], dtype=float)[(ticks - 1) % SLOTS]
    if price_mode == ORACLE_S4:
        flat = np.asarray(source["prices"], dtype=float).reshape(-1)
        index = ticks - 1
        if np.any(index < 0) or np.any(index >= flat.size):
            raise ValueError("oracle tick index outside the loaded S4 array")
        return flat[index]
    if price_mode == CAUSAL_S4_WEEKDAY4W:
        frozen = np.asarray(frozen_hat, dtype=float)
        if frozen.ndim != 2 or frozen.shape[1] != SLOTS:
            raise ValueError("weekday4 sequential planning requires frozen hats of shape (horizon_days, 144)")
        target = (ticks - 1) // SLOTS
        slot = (ticks - 1) % SLOTS
        offset = target - int(day)
        if np.any(offset < 0) or np.any(offset >= frozen.shape[0]):
            raise ValueError("tick target outside the 00:00 frozen weekday4 price table")
        return frozen[offset, slot]
    if price_mode != CAUSAL_S4_MEAN7:
        raise ValueError(f"unsupported sequential price mode: {price_mode}")
    if frozen_hat is None or np.asarray(frozen_hat).shape != (SLOTS,):
        raise ValueError("causal sequential planning requires a frozen 144-slot p_hat")
    return np.asarray(frozen_hat, dtype=float)[(ticks - 1) % SLOTS]


def settlement_prices(source, day, *, price_mode):
    """Delivery-slot actual prices used by every financial term after execution."""
    if price_mode == S1_FIXED:
        return np.asarray(source["fixed_prices"], dtype=float).copy()
    if "prices" not in source:
        raise ValueError("actual Attachment-4 prices are required for Q4 settlement")
    return np.asarray(source["prices"][day], dtype=float).copy()


def freeze_day_price_hat(
    source, day, *,
    price_mode=CAUSAL_S4_MEAN7,
    window=DEFAULT_WINDOW,
    horizon_days=SEQUENTIAL_FROZEN_TARGET_DAYS,
):
    """00:00 price forecast; later releases reuse this vector or table."""
    if price_mode in (S1_FIXED, S1_PROXY):
        hat = np.asarray(source["fixed_prices"], dtype=float).copy()
        return hat, {
            "estimator": "S1_fixed" if price_mode == S1_FIXED else "S1_proxy_planning",
            "causal": True,
            "implementable": True,
            "frozen_at": "d 00:00",
        }
    if price_mode == ORACLE_S4:
        return None, {
            "estimator": "S4_perfect_price_oracle",
            "causal": False,
            "implementable": False,
            "role": ORACLE_ROLE,
            "frozen_at": None,
        }
    history = np.asarray(source["prices"][:day], dtype=float) if day else np.zeros((0, SLOTS))
    if price_mode == CAUSAL_S4_WEEKDAY4W:
        if horizon_days < 1:
            raise ValueError("weekday4 freeze horizon_days must be at least 1")
        indices = np.arange(day, dtype=int)
        dates = np.asarray(source["dates"][:day], dtype=str) if day else np.asarray([], dtype=str)
        hats = []
        targets = []
        for offset in range(int(horizon_days)):
            hat, meta = forecast_weekday4_weighted(
                history, indices, int(day) + offset, history_dates=dates, recent_window=window,
            )
            hats.append(hat)
            targets.append(meta)
        table = np.vstack(hats)
        return table, _pythonize({
            "estimator": "weekday4_weighted",
            "frozen_at": "d 00:00",
            "frozen_start_day": int(day),
            "horizon_days": int(horizon_days),
            "causal": True,
            "implementable": True,
            "targets": targets,
            "exclude_from_forecast_error": bool(
                targets and targets[0].get("exclude_from_forecast_error")
            ),
        })
    if price_mode != CAUSAL_S4_MEAN7:
        raise ValueError(f"unsupported sequential price mode: {price_mode}")
    hat, meta = forecast_completed_same_slot(history, window=window)
    meta["frozen_at"] = "d 00:00"
    return hat, meta

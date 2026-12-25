"""Pure-Python statistical forecasting with chronological validation and strict guardrails.

Never invents forecasts when historical data is too sparse. Compares transparent baselines
(naive, seasonal-naive, moving average, simple exponential smoothing, Holt linear trend)
on time-ordered validation splits and reports MAE, RMSE, residual intervals, and limitations.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from typing import Any

ENGINE_VERSION = "1.0.0-stats"
MIN_OBSERVATIONS = 6
MIN_SEASONAL_OBSERVATIONS = 12


def _infer_step_days(dates: list[date]) -> tuple[str, int]:
    if len(dates) < 2:
        return "irregular", 30
    gaps = [(dates[i] - dates[i - 1]).days for i in range(1, len(dates)) if (dates[i] - dates[i - 1]).days > 0]
    if not gaps:
        return "irregular", 30
    gaps.sort()
    med = gaps[len(gaps) // 2]
    if med <= 2:
        return "daily", 1
    if 5 <= med <= 9:
        return "weekly", 7
    if 25 <= med <= 35:
        return "monthly", 30
    if 80 <= med <= 100:
        return "quarterly", 90
    return "custom", med


def _advance_date(last: date, step_label: str, step_days: int, k: int) -> str:
    if step_label == "monthly":
        m = last.month - 1 + k
        y = last.year + m // 12
        mo = m % 12 + 1
        d = min(last.day, 28)
        return date(y, mo, d).isoformat()
    if step_label == "quarterly":
        m = last.month - 1 + (k * 3)
        y = last.year + m // 12
        mo = m % 12 + 1
        d = min(last.day, 28)
        return date(y, mo, d).isoformat()
    return (last + timedelta(days=step_days * k)).isoformat()


def _mae(actual: list[float], pred: list[float]) -> float:
    return round(sum(abs(a - p) for a, p in zip(actual, pred)) / len(actual), 4)


def _rmse(actual: list[float], pred: list[float]) -> float:
    return round(math.sqrt(sum((a - p) ** 2 for a, p in zip(actual, pred)) / len(actual)), 4)


def _naive_forecast(train: list[float], h: int) -> list[float]:
    return [train[-1]] * h


def _moving_average_forecast(train: list[float], h: int, window: int = 3) -> list[float]:
    w = min(window, len(train))
    avg = sum(train[-w:]) / w
    return [avg] * h


def _seasonal_naive_forecast(train: list[float], h: int, period: int) -> list[float]:
    out = []
    for i in range(h):
        out.append(train[len(train) - period + (i % period)])
    return out


def _ses_forecast(train: list[float], h: int, alpha: float = 0.4) -> list[float]:
    level = train[0]
    for y in train[1:]:
        level = alpha * y + (1 - alpha) * level
    return [level] * h


def _holt_forecast(train: list[float], h: int, alpha: float = 0.45, beta: float = 0.2) -> list[float]:
    if len(train) < 2:
        return [train[-1]] * h
    level = train[0]
    trend = train[1] - train[0]
    for y in train[1:]:
        prev_level = level
        level = alpha * y + (1 - alpha) * (level + trend)
        trend = beta * (level - prev_level) + (1 - beta) * trend
    return [level + (i + 1) * trend for i in range(h)]


def run_time_series_forecast(
    observations: list[dict[str, Any]],
    metric_label: str,
    unit: str,
    horizon: int = 3,
    allow_negative: bool = False,
) -> dict[str, Any]:
    """Run chronologically validated statistical forecasting on dated observations.

    Each item must have keys: date (YYYY-MM-DD), value (float).
    """
    horizon = max(1, min(12, int(horizon)))
    cleaned: list[tuple[date, float]] = []
    for obs in observations:
        raw_d = str(obs.get("date") or "").strip()[:10]
        raw_v = obs.get("value")
        try:
            d = date.fromisoformat(raw_d)
            v = float(raw_v)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(v):
            continue
        if not allow_negative and v < 0:
            continue
        cleaned.append((d, v))

    # Deduplicate same date by averaging deterministically and sort strictly chronologically
    by_date: dict[date, list[float]] = {}
    for d, v in cleaned:
        by_date.setdefault(d, []).append(v)
    ordered = sorted((d, sum(vs) / len(vs)) for d, vs in by_date.items())

    if len(ordered) < MIN_OBSERVATIONS:
        desc = None
        if ordered:
            vs = [v for _, v in ordered]
            desc = {
                "count": len(vs),
                "min": round(min(vs), 4),
                "max": round(max(vs), 4),
                "mean": round(sum(vs) / len(vs), 4),
                "latest_value": round(vs[-1], 4),
                "first_date": ordered[0][0].isoformat(),
                "last_date": ordered[-1][0].isoformat(),
            }
        return {
            "status": "insufficient_data",
            "engine_version": ENGINE_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "metric_label": metric_label,
            "unit": unit,
            "row_count": len(ordered),
            "minimum_required": MIN_OBSERVATIONS,
            "reason": (
                f"Only {len(ordered)} dated observation(s) available for {metric_label}. "
                f"At least {MIN_OBSERVATIONS} chronological observations are required before running a validated forecast. "
                "Use assumption-based scenario planning instead of statistical forecasting until sufficient history is collected."
            ),
            "descriptive_summary": desc,
            "historical": [{"date": d.isoformat(), "value": round(v, 4), "data_class": "observed"} for d, v in ordered],
            "forecast": [],
            "baseline_comparison": [],
        }

    dates = [d for d, _ in ordered]
    values = [v for _, v in ordered]
    freq_label, step_days = _infer_step_days(dates)

    # Check missing periods & simple IQR outliers (reported transparently, not silently deleted)
    missing_gaps = 0
    for i in range(1, len(dates)):
        gap = (dates[i] - dates[i - 1]).days
        if step_days > 0 and gap > step_days * 1.65:
            missing_gaps += 1

    sorted_vals = sorted(values)
    q1 = sorted_vals[len(sorted_vals) // 4]
    q3 = sorted_vals[(len(sorted_vals) * 3) // 4]
    iqr = q3 - q1
    outliers = [
        {"date": dates[i].isoformat(), "value": round(values[i], 4)}
        for i in range(len(values))
        if iqr > 0 and (values[i] < q1 - 2.2 * iqr or values[i] > q3 + 2.2 * iqr)
    ]

    # Strict chronological train/validation split (no random shuffling / no future leakage)
    val_size = max(2, min(4, len(values) // 3))
    train_vals = values[:-val_size]
    val_vals = values[-val_size:]
    val_dates = dates[-val_size:]

    candidates: list[tuple[str, str, Any]] = [
        ("naive", "Naive (last value baseline)", lambda tr, h: _naive_forecast(tr, h)),
        ("moving_average_3", "Moving average (3-period)", lambda tr, h: _moving_average_forecast(tr, h, 3)),
        ("simple_exp_smoothing", "Simple exponential smoothing (α=0.4)", lambda tr, h: _ses_forecast(tr, h, 0.4)),
        ("holt_linear", "Holt linear trend (α=0.45, β=0.2)", lambda tr, h: _holt_forecast(tr, h, 0.45, 0.2)),
    ]
    seasonal_period = 12 if freq_label == "monthly" else 4 if freq_label == "quarterly" else 7 if freq_label == "daily" else 0
    if seasonal_period and len(train_vals) >= seasonal_period:
        candidates.append((
            "seasonal_naive",
            f"Seasonal naive (period={seasonal_period})",
            lambda tr, h, sp=seasonal_period: _seasonal_naive_forecast(tr, h, sp),
        ))

    evaluations: list[dict[str, Any]] = []
    for key, label, fn in candidates:
        preds = fn(train_vals, len(val_vals))
        if not allow_negative:
            preds = [max(0.0, p) for p in preds]
        evaluations.append({
            "model_key": key,
            "model_label": label,
            "mae": _mae(val_vals, preds),
            "rmse": _rmse(val_vals, preds),
            "val_predictions": [round(p, 4) for p in preds],
        })

    evaluations.sort(key=lambda e: (e["rmse"], e["mae"]))
    winner = evaluations[0]
    naive_eval = next(e for e in evaluations if e["model_key"] == "naive")
    selected_fn = next(fn for k, _, fn in candidates if k == winner["model_key"])

    raw_future = selected_fn(values, horizon)
    raw_naive_future = _naive_forecast(values, horizon)
    if not allow_negative:
        raw_future = [max(0.0, p) for p in raw_future]
        raw_naive_future = [max(0.0, p) for p in raw_naive_future]

    resid_std = winner["rmse"]
    forecast_points = []
    for k in range(horizon):
        f_val = raw_future[k]
        # Widening uncertainty band proportional to sqrt(horizon step)
        band = 1.645 * resid_std * math.sqrt(k + 1)
        low = f_val - band if allow_negative else max(0.0, f_val - band)
        high = f_val + band
        forecast_points.append({
            "date": _advance_date(dates[-1], freq_label, step_days, k + 1),
            "value": round(f_val, 4),
            "baseline_naive": round(raw_naive_future[k], 4),
            "lower_90": round(low, 4),
            "upper_90": round(high, 4),
            "data_class": "forecast",
        })

    limitations = [
        "Forecast is strictly statistical and assumes past patterns continue without structural shocks.",
        f"Uncertainty bands are approximate residual intervals (±1.645 × RMSE × √h) derived from {val_size} chronological holdout point(s).",
    ]
    if missing_gaps > 0:
        limitations.append(f"Detected {missing_gaps} irregular time gap(s) in the observed series; missing periods were not interpolated.")
    if outliers:
        limitations.append(f"Detected {len(outliers)} potential outlier(s) retained as observed; review source accuracy before acting.")
    if winner["model_key"] != "naive" and winner["rmse"] >= naive_eval["rmse"]:
        limitations.append("Selected model did not outperform the naive last-value baseline on validation.")
    if len(values) < MIN_SEASONAL_OBSERVATIONS:
        limitations.append(f"Series has {len(values)} points (< {MIN_SEASONAL_OBSERVATIONS}); seasonal decomposition may be unsupported.")

    return {
        "status": "completed",
        "engine_version": ENGINE_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "metric_label": metric_label,
        "unit": unit,
        "row_count": len(values),
        "frequency": freq_label,
        "training_period": f"{dates[0].isoformat()} to {dates[-val_size - 1].isoformat()}",
        "validation_period": f"{val_dates[0].isoformat()} to {val_dates[-1].isoformat()}",
        "full_history_period": f"{dates[0].isoformat()} to {dates[-1].isoformat()}",
        "horizon": horizon,
        "selected_model": winner["model_key"],
        "selected_model_label": winner["model_label"],
        "mae": winner["mae"],
        "rmse": winner["rmse"],
        "baseline_naive_rmse": naive_eval["rmse"],
        "beats_baseline": winner["rmse"] < naive_eval["rmse"],
        "missing_gaps": missing_gaps,
        "outliers": outliers,
        "baseline_comparison": [
            {
                "model_key": e["model_key"],
                "model_label": e["model_label"],
                "mae": e["mae"],
                "rmse": e["rmse"],
            }
            for e in evaluations
        ],
        "historical": [{"date": d.isoformat(), "value": round(v, 4), "data_class": "observed"} for d, v in ordered],
        "forecast": forecast_points,
        "limitations": limitations,
    }

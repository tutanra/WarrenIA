"""Reglas de la última sesión cerrada en Nueva York."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

NY = ZoneInfo("America/New_York")
SESSION_CLOSE = time(16, 0)
MIN_BARS = 200


def as_ny(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(NY)
    if now.tzinfo is None:
        return now.replace(tzinfo=NY)
    return now.astimezone(NY)


def previous_weekday(day: date) -> date:
    cursor = day - timedelta(days=1)
    while cursor.weekday() >= 5:
        cursor -= timedelta(days=1)
    return cursor


def expected_last_session(now: datetime | None = None) -> date:
    """Último día laborable cuya sesión de contado ya ha cerrado."""
    current = as_ny(now)
    if current.weekday() < 5 and current.time() >= SESSION_CLOSE:
        return current.date()
    return previous_weekday(current.date())


def earnings_span(now: datetime | None = None, days: int = 7) -> tuple[date, date]:
    """Hoy y los `days` días naturales siguientes, en calendario de Nueva York."""
    today = as_ny(now).date()
    return today, today + timedelta(days=days)


def trim_to_last_close(frame: pd.DataFrame, now: datetime | None = None) -> pd.DataFrame:
    """Quita la vela del día en curso si el mercado de contado aún no ha cerrado."""
    if frame.empty:
        return frame
    out = frame.copy()
    index = pd.to_datetime(out.index)
    if getattr(index, "tz", None) is not None:
        index = index.tz_convert(NY).tz_localize(None)
    out.index = pd.DatetimeIndex(index)
    out = out[~out.index.duplicated(keep="last")].sort_index()
    current = as_ny(now)
    if current.weekday() < 5 and current.time() < SESSION_CLOSE:
        cutoff = pd.Timestamp(current.date())
        out = out[out.index.normalize() < cutoff]
    return out


def history_covers_session(
    frame: pd.DataFrame,
    now: datetime | None = None,
    min_bars: int = MIN_BARS,
) -> bool:
    if frame is None or len(frame) < min_bars:
        return False
    last = pd.Timestamp(frame.index[-1]).date()
    return last >= expected_last_session(now)

"""Precio disponible en un día y una hora, y cómo mostrar esa orden."""

from __future__ import annotations

from datetime import date, datetime

import pandas as pd

from warrenia.domain.calendar import NY, SESSION_CLOSE, as_ny


def price_as_of(frame: pd.DataFrame | None, moment: datetime) -> tuple[date, float] | None:
    """Último cierre ya conocido en ese instante.

    Una vela diaria cuenta a partir de las 16:00 de Nueva York. Una vela con hora
    cuenta desde su propio minuto.
    """
    if frame is None or frame.empty or "close" not in frame.columns:
        return None
    limit = as_ny(moment)
    chosen: tuple[datetime, float] | None = None
    index = _as_ny_naive(frame)
    for stamp, close in zip(index, frame["close"]):
        available = _available(pd.Timestamp(stamp))
        if available > limit:
            continue
        try:
            value = float(close)
        except (TypeError, ValueError):
            continue
        if value <= 0:
            continue
        if chosen is None or available >= chosen[0]:
            chosen = (available, value)
    if chosen is None:
        return None
    return chosen[0].date(), chosen[1]


def order_clock(moment: datetime) -> str:
    """Día y hora de la orden en local y, si difiere, en Nueva York."""
    ny = as_ny(moment)
    local = moment.astimezone() if moment.tzinfo is not None else moment.replace(tzinfo=NY)
    ny_text = ny.strftime("%d/%m/%Y %H:%M")
    local_text = local.strftime("%d/%m/%Y %H:%M")
    if ny_text == local_text:
        return f"{ny_text} (Nueva York)"
    return f"{local_text} local · {ny_text} Nueva York"


def _as_ny_naive(frame: pd.DataFrame) -> pd.DatetimeIndex:
    index = pd.to_datetime(frame.index)
    if getattr(index, "tz", None) is not None:
        index = index.tz_convert(NY).tz_localize(None)
    return pd.DatetimeIndex(index)


def _available(stamp: pd.Timestamp) -> datetime:
    wall = stamp.to_pydatetime()
    if wall.hour == 0 and wall.minute == 0 and wall.second == 0 and wall.microsecond == 0:
        return datetime.combine(wall.date(), SESSION_CLOSE, tzinfo=NY)
    return wall.replace(tzinfo=NY)

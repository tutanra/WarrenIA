"""Serie corta para dibujar el recorrido de una compra."""

from __future__ import annotations

from datetime import date


def position_course(
    closes: list[float] | None,
    buy_price: float,
    current: float | None,
    limit: int = 60,
) -> list[float]:
    """Últimos cierres, con el precio actual al final si todavía no está en la serie."""
    series = [float(value) for value in (closes or []) if value and value > 0]
    if not series and buy_price > 0:
        series = [float(buy_price)]
    if current is not None and current > 0 and (not series or abs(series[-1] - current) > 0.0001):
        series.append(float(current))
    if limit > 0 and len(series) > limit:
        series = sample_course(series, limit)
    return series


def sample_course(series: list[float], limit: int = 60) -> list[float]:
    """Reparte el recorrido en pocos puntos y conserva el inicio y el final."""
    if limit <= 0 or len(series) <= limit:
        return list(series)
    if limit == 1:
        return [series[-1]]
    last = len(series) - 1
    picked: list[float] = []
    seen: set[int] = set()
    for index in range(limit):
        chosen = round(index * last / (limit - 1))
        if chosen in seen:
            continue
        seen.add(chosen)
        picked.append(series[chosen])
    return picked


def closes_since_buy(frame: object, buy_session: date) -> list[float]:
    """Cierres desde la compra. Si hay menos de dos, usa las últimas sesiones guardadas."""
    if frame is None or getattr(frame, "empty", True):
        return []
    try:
        days = [_session_day(stamp) for stamp in frame.index]
        since_buy = frame[[day >= buy_session for day in days]]
    except (AttributeError, TypeError, ValueError):
        since_buy = frame
    chosen = since_buy if len(since_buy) >= 2 else frame.tail(40)
    return [float(value) for value in chosen["close"].tolist()]


def _session_day(stamp: object) -> date:
    if isinstance(stamp, date) and not hasattr(stamp, "hour"):
        return stamp
    moment = stamp.to_pydatetime() if hasattr(stamp, "to_pydatetime") else stamp
    if hasattr(moment, "date"):
        return moment.date()
    raise TypeError("La sesión no tiene fecha.")

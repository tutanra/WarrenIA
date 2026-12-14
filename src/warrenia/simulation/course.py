"""Serie corta para dibujar el recorrido de una compra."""

from __future__ import annotations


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
        series = series[-limit:]
    return series

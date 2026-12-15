"""Sesión de contado de Dow Jones y Nasdaq, en hora de Nueva York."""

from __future__ import annotations

from datetime import datetime, time

from warrenia.domain.calendar import as_ny

OPEN = time(9, 30)
CLOSE = time(16, 0)
MARKETS = ("Dow Jones", "Nasdaq")


def day_fraction(moment: datetime) -> float:
    """Posición del instante en el día de Nueva York, de 0 a 1."""
    current = as_ny(moment)
    seconds = current.hour * 3600 + current.minute * 60 + current.second
    return seconds / 86_400


def session_fraction(clock: time) -> float:
    """Posición de una hora dentro del día de Nueva York."""
    seconds = clock.hour * 3600 + clock.minute * 60 + clock.second
    return seconds / 86_400


def session_state(moment: datetime) -> str:
    """open, before, after o weekend."""
    current = as_ny(moment)
    if current.weekday() >= 5:
        return "weekend"
    clock = current.time().replace(microsecond=0)
    if clock < OPEN:
        return "before"
    if clock >= CLOSE:
        return "after"
    return "open"

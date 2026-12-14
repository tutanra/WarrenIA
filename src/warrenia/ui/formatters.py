"""Texto de la tabla y de la cabecera."""

from __future__ import annotations

from datetime import date

MONTHS = (
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
)


def session_label(day: date | None) -> str:
    if day is None:
        return "Sesión de cierre  ·  pendiente"
    return f"Sesión de cierre  ·  {day.day} {MONTHS[day.month - 1]} {day.year}"


def price(value: float) -> str:
    return f"{value:,.2f}"


def points(value: float, digits: int = 2) -> str:
    return f"{value:,.{digits}f}"


def shares(value: float) -> str:
    return f"{value:,.0f}"


def money(value: float) -> str:
    absolute = abs(value)
    if absolute >= 1_000_000_000_000:
        return f"{value / 1_000_000_000_000:.2f} T"
    if absolute >= 1_000_000_000:
        return f"{value / 1_000_000_000:.2f} B"
    if absolute >= 1_000_000:
        return f"{value / 1_000_000:.2f} M"
    return f"{value:,.0f}"

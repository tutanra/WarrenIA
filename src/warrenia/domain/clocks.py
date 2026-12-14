"""Reloj de Nueva York y reloj local."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from warrenia.domain.calendar import as_ny

_MONTHS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")


def describe_clocks(moment: datetime, local_zone: ZoneInfo | None = None) -> tuple[str, str]:
    """Dos líneas: la hora de Nueva York y la hora local del mismo instante."""
    if moment.tzinfo is None:
        zone = local_zone or datetime.now().astimezone().tzinfo
        moment = moment.replace(tzinfo=zone)
    local = moment.astimezone(local_zone) if local_zone is not None else moment.astimezone()
    return _line(as_ny(moment), "Nueva York"), _line(local, "Local")


def _line(moment: datetime, label: str) -> str:
    return f"{label}  {moment.day} {_MONTHS[moment.month - 1]}  {moment.strftime('%H:%M:%S')}"

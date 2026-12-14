"""Screener y calendario de resultados de Nasdaq."""

from __future__ import annotations

from datetime import date, timedelta

from warrenia.data.http import get_json
from warrenia.domain.models import EarningsEvent, Listing

SCREENER_URL = "https://api.nasdaq.com/api/screener/stocks"
EARNINGS_URL = "https://api.nasdaq.com/api/calendar/earnings"
PAGE_SIZE = 100


def parse_market_cap(raw: object) -> float | None:
    if raw is None:
        return None
    text = str(raw).strip().replace("$", "").replace(",", "").replace(" ", "")
    if text.upper() in {"", "N/A", "NA", "NONE", "—", "-"}:
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    if value <= 0:
        return None
    return value


def timing_label(raw: object) -> str:
    key = str(raw or "").lower().replace("_", "-")
    if "pre" in key:
        return "Antes de la apertura"
    if "after" in key:
        return "Tras el cierre"
    return "Sin hora"


def _rows(payload: dict) -> tuple[list[dict], int | None, str]:
    data = payload.get("data") or {}
    table = data.get("table") or {}
    rows = table.get("rows")
    if rows is None:
        rows = data.get("rows") or []
    total = data.get("totalrecords")
    as_of = str(data.get("asof") or data.get("asOf") or table.get("asOf") or "")
    return list(rows), None if total is None else int(total), as_of


def fetch_nasdaq_listings() -> tuple[list[Listing], str]:
    """Universo Nasdaq de capitalización mega, grande y media."""
    collected: list[Listing] = []
    seen: set[str] = set()
    offset = 0
    as_of = ""
    for _ in range(100):
        payload = get_json(
            SCREENER_URL,
            params={
                "tableonly": "true",
                "limit": PAGE_SIZE,
                "offset": offset,
                "exchange": "nasdaq",
                "marketcap": "mega|large|mid",
            },
        )
        rows, total, page_as_of = _rows(payload)
        if page_as_of:
            as_of = page_as_of
        if not rows:
            break
        for row in rows:
            symbol = str(row.get("symbol") or "").strip().upper()
            if not symbol or symbol in seen:
                continue
            seen.add(symbol)
            name = str(row.get("name") or symbol).strip()
            collected.append(
                Listing(
                    symbol=symbol,
                    name=name,
                    market_cap=parse_market_cap(row.get("marketCap")),
                    on_nasdaq=True,
                    on_dow=False,
                )
            )
        offset += len(rows)
        if total is not None and offset >= total:
            break
    collected.sort(key=lambda item: item.symbol)
    return collected, as_of


def fetch_earnings(start: date, end: date) -> dict[str, EarningsEvent]:
    """Primer anuncio de cada símbolo dentro del intervalo, inclusive."""
    found: dict[str, EarningsEvent] = {}
    cursor = start
    while cursor <= end:
        payload = get_json(EARNINGS_URL, params={"date": cursor.isoformat()})
        rows, _, _ = _rows(payload)
        for row in rows:
            symbol = str(row.get("symbol") or "").strip().upper()
            if not symbol or symbol in found:
                continue
            found[symbol] = EarningsEvent(
                symbol=symbol,
                when=cursor,
                timing=timing_label(row.get("time")),
            )
        cursor += timedelta(days=1)
    return found

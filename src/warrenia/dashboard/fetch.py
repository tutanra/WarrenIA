"""Descarga de las cotizaciones que alimentan el panel y la simulación."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

from warrenia.dashboard.model import MarketBook, MarketQuote, assemble_book, clean_company_name, parse_percent, parse_price
from warrenia.dashboard.store import save_market_book
from warrenia.data.dow import fetch_dow_components
from warrenia.data.http import get_json
from warrenia.data.nasdaq import parse_market_cap
from warrenia.domain.calendar import as_ny

SCREENER_URL = "https://api.nasdaq.com/api/screener/stocks"
PAGE_SIZE = 100
_SYMBOL = re.compile(r"^[A-Z][A-Z0-9.-]{0,9}$")


def fetch_market_book(extra_symbols: list[str] | None = None) -> MarketBook:
    rows = _nasdaq_rows()
    present = {
        str(row.get("symbol") or "").strip().upper()
        for row in rows
        if str(row.get("symbol") or "").strip()
    }
    components, _source = fetch_dow_components()
    needed: list[str] = []
    for symbol, _name in components:
        if symbol not in present and symbol not in needed:
            needed.append(symbol)
    for raw in extra_symbols or []:
        symbol = raw.strip().upper()
        if _SYMBOL.fullmatch(symbol) and symbol not in present and symbol not in needed:
            needed.append(symbol)
    book = assemble_book(rows, components, _fetch_many(needed), as_ny())
    save_market_book(book)
    return book


def _nasdaq_rows() -> list[dict]:
    collected: list[dict] = []
    offset = 0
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
        data = payload.get("data") or {}
        table = data.get("table") or {}
        rows = table.get("rows")
        if rows is None:
            rows = data.get("rows") or []
        if not rows:
            break
        collected.extend(row for row in rows if isinstance(row, dict))
        offset += len(rows)
        total = data.get("totalrecords")
        if total is not None and offset >= int(total):
            break
    if not collected:
        raise RuntimeError("el screener de Nasdaq no devolvió valores")
    return collected


def _fetch_many(symbols: list[str]) -> dict[str, MarketQuote]:
    if not symbols:
        return {}
    found: dict[str, MarketQuote] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for quote in pool.map(_fetch_one, symbols):
            if quote is not None:
                found[quote.symbol] = quote
    return found


def _fetch_one(symbol: str) -> MarketQuote | None:
    try:
        info = get_json(
            f"https://api.nasdaq.com/api/quote/{symbol}/info",
            params={"assetclass": "stocks"},
        )
        data = info.get("data") or {}
        primary = data.get("primaryData") or {}
        price = parse_price(primary.get("lastSalePrice"))
        if price is None:
            return None
        change = parse_percent(primary.get("percentageChange"))
        summary = get_json(
            f"https://api.nasdaq.com/api/quote/{symbol}/summary",
            params={"assetclass": "stocks"},
        )
        stats = (summary.get("data") or {}).get("summaryData") or {}
        cap_row = stats.get("MarketCap") or {}
        cap = parse_market_cap(cap_row.get("value") if isinstance(cap_row, dict) else None) or 0.0
        name = clean_company_name(str(data.get("companyName") or symbol), symbol)
        return MarketQuote(
            symbol=symbol,
            name=name,
            price=price,
            change_pct=0.0 if change is None else change,
            market_cap=cap,
            markets=frozenset(),
        )
    except (RuntimeError, TypeError, ValueError):
        return None

"""Descarga de las cotizaciones que alimentan el panel y la simulación."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

import requests

from warrenia.dashboard.model import (
    IndexLevel,
    MarketBook,
    MarketQuote,
    assemble_book,
    clean_company_name,
    index_from_yahoo,
    parse_percent,
    parse_price,
)
from warrenia.dashboard.store import save_market_book
from warrenia.data.dow import fetch_dow_components
from warrenia.data.http import HEADERS, get_json
from warrenia.data.nasdaq import parse_market_cap
from warrenia.data.nasdaq100 import fetch_nasdaq100_components
from warrenia.domain.calendar import as_ny

INDEX_SYMBOLS = {"dow": "^DJI", "nasdaq": "^NDX"}

SCREENER_URL = "https://api.nasdaq.com/api/screener/stocks"
PAGE_SIZE = 100
_SYMBOL = re.compile(r"^[A-Z][A-Z0-9.-]{0,9}$")


def fetch_market_book(
    extra_symbols: list[str] | None = None,
    previous: MarketBook | None = None,
) -> MarketBook:
    rows = _nasdaq_rows()
    present = {
        str(row.get("symbol") or "").strip().upper()
        for row in rows
        if str(row.get("symbol") or "").strip()
    }
    components, _source = fetch_dow_components()
    nasdaq100, _ndx_source = fetch_nasdaq100_components()
    needed: list[str] = []
    for symbol, _name in (*components, *nasdaq100):
        if symbol not in present and symbol not in needed:
            needed.append(symbol)
    for raw in extra_symbols or []:
        symbol = raw.strip().upper()
        if _SYMBOL.fullmatch(symbol) and symbol not in needed:
            needed.append(symbol)
    supplements = _fetch_many(needed)
    missing = [symbol for symbol in needed if symbol not in supplements]
    if missing:
        supplements.update(_fetch_many(missing, workers=2))
    book = assemble_book(rows, components, supplements, as_ny(), nasdaq100)
    book = _keep_previous_live(book, previous, needed, supplements)
    book = MarketBook(
        updated_at=book.updated_at,
        quotes=book.quotes,
        indexes=_merge_indexes(previous, fetch_indexes()),
    )
    save_market_book(book)
    return book


def fetch_indexes() -> dict[str, IndexLevel]:
    """Dow Jones y Nasdaq 100, con su variación del día."""
    found: dict[str, IndexLevel] = {}
    for key, symbol in INDEX_SYMBOLS.items():
        try:
            response = requests.get(
                f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
                params={"interval": "1d", "range": "5d"},
                headers=HEADERS,
                timeout=15,
            )
            response.raise_for_status()
            level = index_from_yahoo(response.json())
        except (requests.RequestException, ValueError, TypeError):
            continue
        if level is not None:
            found[key] = level
    return found


def _merge_indexes(previous: MarketBook | None, fresh: dict[str, IndexLevel]) -> dict[str, IndexLevel]:
    kept = {} if previous is None else dict(previous.indexes)
    kept.update(fresh)
    return kept


def patch_book(book: MarketBook, symbols: list[str]) -> MarketBook | None:
    """Actualiza ya el precio en vivo de la cartera, sin esperar al listado completo."""
    wanted: list[str] = []
    for raw in symbols:
        symbol = str(raw).strip().upper()
        if _SYMBOL.fullmatch(symbol) and symbol not in wanted:
            wanted.append(symbol)
    live = _fetch_many(wanted)
    if not live:
        return None
    quotes = dict(book.quotes)
    for symbol, extra in live.items():
        current = quotes.get(symbol)
        quotes[symbol] = extra if current is None else current.with_live(extra)
    updated = MarketBook(updated_at=as_ny(), quotes=quotes, indexes=book.indexes)
    save_market_book(updated)
    return updated


def _keep_previous_live(
    book: MarketBook,
    previous: MarketBook | None,
    wanted: list[str],
    fetched: dict[str, MarketQuote],
) -> MarketBook:
    """Si la cotización suelta falla, no se vuelve al precio viejo del listado."""
    if previous is None:
        return book
    quotes = dict(book.quotes)
    changed = False
    for symbol in wanted:
        if symbol in fetched:
            continue
        old = previous.quotes.get(symbol)
        if old is None:
            continue
        current = quotes.get(symbol)
        quotes[symbol] = old if current is None else current.with_live(old)
        changed = True
    if not changed:
        return book
    return MarketBook(updated_at=book.updated_at, quotes=quotes, indexes=book.indexes)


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


def _fetch_many(symbols: list[str], workers: int = 4) -> dict[str, MarketQuote]:
    if not symbols:
        return {}
    found: dict[str, MarketQuote] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for quote in pool.map(_fetch_one, symbols):
            if quote is not None:
                found[quote.symbol] = quote
    return found


def _fetch_one(symbol: str) -> MarketQuote | None:
    if "." in symbol:
        return _fetch_yahoo_quote(symbol)
    return _fetch_nasdaq(symbol)


def _fetch_nasdaq(symbol: str) -> MarketQuote | None:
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
        name = clean_company_name(str(data.get("companyName") or symbol), symbol)
        cap = _market_cap(symbol)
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


def _fetch_yahoo_quote(symbol: str) -> MarketQuote | None:
    """ETC y fondos cotizan en Yahoo con el sufijo de la bolsa, no en Nasdaq."""
    try:
        response = requests.get(
            f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
            params={"interval": "1d", "range": "5d"},
            headers=HEADERS,
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()
        results = (payload.get("chart") or {}).get("result") or []
    except (requests.RequestException, ValueError, TypeError):
        return None
    if not results or not isinstance(results[0], dict):
        return None
    meta = results[0].get("meta") or {}
    price = parse_price(meta.get("regularMarketPrice"))
    if price is None:
        return None
    change = parse_percent(meta.get("regularMarketChangePercent"))
    name = str(meta.get("longName") or meta.get("shortName") or symbol)
    return MarketQuote(
        symbol=symbol,
        name=clean_company_name(name, symbol),
        price=price,
        change_pct=0.0 if change is None else change,
        market_cap=0.0,
        markets=frozenset(),
        currency=str(meta.get("currency") or "USD"),
    )


def _market_cap(symbol: str) -> float:
    try:
        summary = get_json(
            f"https://api.nasdaq.com/api/quote/{symbol}/summary",
            params={"assetclass": "stocks"},
        )
        stats = (summary.get("data") or {}).get("summaryData") or {}
        cap_row = stats.get("MarketCap") or {}
        return parse_market_cap(cap_row.get("value") if isinstance(cap_row, dict) else None) or 0.0
    except (RuntimeError, TypeError, ValueError):
        return 0.0

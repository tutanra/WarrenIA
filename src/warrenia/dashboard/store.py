"""Copia local de las cotizaciones del panel."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from warrenia.dashboard.model import IndexLevel, MarketBook, MarketQuote
from warrenia.paths import market_path


def save_market_book(book: MarketBook, path: Path | None = None) -> None:
    file = path or market_path()
    file.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "updated_at": book.updated_at.isoformat(),
        "quotes": [
            {
                "symbol": quote.symbol,
                "name": quote.name,
                "price": quote.price,
                "change_pct": quote.change_pct,
                "market_cap": quote.market_cap,
                "markets": sorted(quote.markets),
                "currency": quote.currency,
            }
            for quote in sorted(book.quotes.values(), key=lambda item: item.symbol)
        ],
        "indexes": {
            key: {"price": level.price, "change_pct": level.change_pct}
            for key, level in sorted(book.indexes.items())
        },
    }
    file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def load_market_book(path: Path | None = None) -> MarketBook | None:
    file = path or market_path()
    if not file.exists():
        return None
    try:
        payload = json.loads(file.read_text(encoding="utf-8"))
        updated = datetime.fromisoformat(str(payload["updated_at"]))
        quotes: dict[str, MarketQuote] = {}
        for row in payload["quotes"]:
            symbol = str(row["symbol"]).strip().upper()
            price = float(row["price"])
            if not symbol or price <= 0:
                continue
            quotes[symbol] = MarketQuote(
                symbol=symbol,
                name=str(row.get("name") or symbol),
                price=price,
                change_pct=float(row.get("change_pct") or 0),
                market_cap=float(row.get("market_cap") or 0),
                markets=frozenset(str(item) for item in row.get("markets") or []),
                currency=str(row.get("currency") or "USD"),
            )
        indexes = _load_indexes(payload.get("indexes"))
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        return None
    if updated.tzinfo is None:
        return None
    return MarketBook(updated_at=updated, quotes=quotes, indexes=indexes)


def _load_indexes(raw: object) -> dict[str, IndexLevel]:
    if not isinstance(raw, dict):
        return {}
    indexes: dict[str, IndexLevel] = {}
    for key, row in raw.items():
        if key not in {"dow", "nasdaq"} or not isinstance(row, dict):
            continue
        try:
            price = float(row["price"])
            change = float(row["change_pct"])
        except (KeyError, TypeError, ValueError):
            continue
        if price <= 0:
            continue
        indexes[str(key)] = IndexLevel(price=price, change_pct=change)
    return indexes

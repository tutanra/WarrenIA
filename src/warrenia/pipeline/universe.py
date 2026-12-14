"""Composición del universo Dow Jones y Nasdaq."""

from __future__ import annotations

from warrenia.domain.models import Listing, ScreenCriteria


def assemble_universe(
    nasdaq: list[Listing],
    dow: list[tuple[str, str]],
    criteria: ScreenCriteria,
) -> list[Listing]:
    by_symbol: dict[str, Listing] = {}
    if criteria.include_nasdaq:
        for item in nasdaq:
            by_symbol[item.symbol] = item
    if criteria.include_dow:
        for symbol, name in dow:
            key = symbol.strip().upper()
            if not key:
                continue
            existing = by_symbol.get(key)
            if existing is None:
                by_symbol[key] = Listing(
                    symbol=key,
                    name=name.strip() or key,
                    market_cap=None,
                    on_nasdaq=False,
                    on_dow=True,
                )
                continue
            by_symbol[key] = Listing(
                symbol=key,
                name=existing.name or name,
                market_cap=existing.market_cap,
                on_nasdaq=True,
                on_dow=True,
            )
    return sorted(by_symbol.values(), key=lambda item: item.symbol)

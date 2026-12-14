"""Protocolo de datos de mercado y la implementación Nasdaq + Yahoo."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Callable, Protocol

import pandas as pd

from warrenia.data.dow import fetch_dow_components
from warrenia.data.nasdaq import fetch_earnings, fetch_nasdaq_listings
from warrenia.data.yahoo import HistoryCache, fetch_market_caps, load_histories
from warrenia.domain.models import EarningsEvent, Listing

ReadyCallback = Callable[[dict[str, pd.DataFrame], int, int], None]
LogCallback = Callable[[str], None]


class MarketDataProvider(Protocol):
    """Fuente intercambiable. La ventana y los indicadores no dependen de ella."""

    def nasdaq_listings(self) -> tuple[list[Listing], str]: ...

    def dow_components(self) -> tuple[list[tuple[str, str]], str]: ...

    def market_caps(self, symbols: list[str]) -> dict[str, float | None]: ...

    def earnings_between(self, start: date, end: date) -> dict[str, EarningsEvent]: ...

    def histories(
        self,
        symbols: list[str],
        now: datetime,
        batch_size: int,
        on_ready: ReadyCallback,
        on_log: LogCallback,
    ) -> None: ...


class NasdaqYahooProvider:
    """Screener de Nasdaq, componentes del Dow y velas diarias de Yahoo."""

    def __init__(self, cache_directory: Path) -> None:
        self.cache = HistoryCache(cache_directory)

    def nasdaq_listings(self) -> tuple[list[Listing], str]:
        return fetch_nasdaq_listings()

    def dow_components(self) -> tuple[list[tuple[str, str]], str]:
        return fetch_dow_components()

    def market_caps(self, symbols: list[str]) -> dict[str, float | None]:
        return fetch_market_caps(symbols)

    def earnings_between(self, start: date, end: date) -> dict[str, EarningsEvent]:
        return fetch_earnings(start, end)

    def histories(
        self,
        symbols: list[str],
        now: datetime,
        batch_size: int,
        on_ready: ReadyCallback,
        on_log: LogCallback,
    ) -> None:
        load_histories(symbols, self.cache, now, batch_size, on_ready, on_log)

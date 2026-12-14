"""Último cierre y precio actual para la simulación."""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import yfinance as yf

from warrenia.data.yahoo import download_batch
from warrenia.domain.calendar import SESSION_CLOSE, as_ny, trim_to_last_close
from warrenia.indicators.ta import sma, wilder_rsi
from warrenia.simulation.sheet import ImportedQuote


def closes_from_frames(
    frames: dict[str, pd.DataFrame],
    now: datetime | None = None,
) -> dict[str, ImportedQuote]:
    """Cierre de la última sesión ya cerrada, con RSI y SMA 200 si hay histórico."""
    quotes: dict[str, ImportedQuote] = {}
    for symbol, frame in frames.items():
        trimmed = trim_to_last_close(frame, now)
        if trimmed.empty:
            continue
        close = float(trimmed["close"].iloc[-1])
        if close <= 0:
            continue
        series = trimmed["close"].to_numpy(dtype=float)
        sma_200 = sma(series, 200) if len(series) >= 200 else None
        rsi_14 = wilder_rsi(series, 14) if len(series) >= 15 else None
        quotes[symbol] = ImportedQuote(
            symbol=symbol,
            name=symbol,
            session_date=pd.Timestamp(trimmed.index[-1]).date(),
            close=close,
            sma_200=None if sma_200 is None else round(sma_200, 4),
            rsi_14=None if rsi_14 is None else round(rsi_14, 2),
        )
    return quotes


def download_purchase_quotes(symbols: list[str]) -> dict[str, ImportedQuote]:
    if not symbols:
        return {}
    frames = download_batch(symbols)
    return closes_from_frames(frames)


def download_current_quotes(symbols: list[str]) -> dict[str, ImportedQuote]:
    """Precio negociable más reciente. La sesión de compra no se toca."""
    if not symbols:
        return {}
    closes = download_purchase_quotes(symbols)
    live = _live_prices(symbols)
    current_day = as_ny().date()
    market_open = _session_in_progress()
    quotes: dict[str, ImportedQuote] = {}
    for symbol in symbols:
        base = closes.get(symbol)
        price = live.get(symbol)
        if price is None and base is None:
            continue
        if price is None and base is not None:
            price = base.close
        session = current_day if market_open else (base.session_date if base else current_day)
        quotes[symbol] = ImportedQuote(
            symbol=symbol,
            name=base.name if base else symbol,
            session_date=session,
            close=float(price),
            sma_200=None if base is None else base.sma_200,
            rsi_14=None if base is None else base.rsi_14,
        )
    return quotes


def _session_in_progress(now: datetime | None = None) -> bool:
    current = as_ny(now)
    return current.weekday() < 5 and current.time() < SESSION_CLOSE


def _live_prices(symbols: list[str]) -> dict[str, float]:
    from concurrent.futures import ThreadPoolExecutor

    def one(symbol: str) -> tuple[str, float | None]:
        try:
            info = yf.Ticker(symbol).fast_info
            raw = getattr(info, "last_price", None)
            if raw is None and hasattr(info, "get"):
                raw = info.get("lastPrice") or info.get("last_price")
            value = float(raw) if raw else None
            if value is None or value <= 0:
                return symbol, None
            return symbol, value
        except Exception:
            return symbol, None

    prices: dict[str, float] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for symbol, value in pool.map(one, symbols):
            if value is not None:
                prices[symbol] = value
    return prices

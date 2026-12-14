"""Último cierre y precio de una hora concreta para la simulación."""

from __future__ import annotations

from datetime import datetime, time, timedelta

import pandas as pd
import yfinance as yf

from warrenia.data.yahoo import download_batch, split_download
from warrenia.domain.calendar import NY, as_ny, trim_to_last_close
from warrenia.indicators.ta import sma, wilder_rsi
from warrenia.simulation.sheet import ImportedQuote
from warrenia.simulation.when import price_as_of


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


def download_purchase_quotes(
    symbols: list[str],
    moment: datetime | None = None,
) -> dict[str, ImportedQuote]:
    if not symbols:
        return {}
    frames = download_batch(symbols)
    if moment is None:
        return closes_from_frames(frames)
    return quotes_as_of(frames, moment, _download_intraday(symbols, moment))


def quotes_as_of(
    daily: dict[str, pd.DataFrame],
    moment: datetime,
    intraday: dict[str, pd.DataFrame] | None = None,
) -> dict[str, ImportedQuote]:
    """Precio negociable en ese instante: intradía si existe y, si no, el cierre anterior."""
    intraday = intraday or {}
    quotes: dict[str, ImportedQuote] = {}
    for symbol in set(daily) | set(intraday):
        hit = price_as_of(intraday.get(symbol), moment) or price_as_of(daily.get(symbol), moment)
        if hit is None:
            continue
        session, close = hit
        sma_200, rsi_14 = _indicators_as_of(daily.get(symbol), moment)
        quotes[symbol] = ImportedQuote(
            symbol=symbol,
            name=symbol,
            session_date=session,
            close=close,
            sma_200=sma_200,
            rsi_14=rsi_14,
        )
    return quotes


def _indicators_as_of(frame: pd.DataFrame | None, moment: datetime) -> tuple[float | None, float | None]:
    if frame is None or frame.empty:
        return None, None
    trimmed = trim_to_last_close(frame, moment)
    if trimmed.empty:
        return None, None
    series = trimmed["close"].to_numpy(dtype=float)
    sma_200 = sma(series, 200) if len(series) >= 200 else None
    rsi_14 = wilder_rsi(series, 14) if len(series) >= 15 else None
    return (
        None if sma_200 is None else round(float(sma_200), 4),
        None if rsi_14 is None else round(float(rsi_14), 2),
    )


def _download_intraday(symbols: list[str], moment: datetime) -> dict[str, pd.DataFrame]:
    ny = as_ny(moment)
    now = as_ny()
    if ny > now or now - ny > timedelta(days=59):
        return {}
    start = datetime.combine(ny.date(), time(9, 30), tzinfo=NY)
    end = min(ny + timedelta(minutes=10), now + timedelta(minutes=1))
    if end <= start:
        return {}
    try:
        downloaded = yf.download(
            tickers=symbols if len(symbols) > 1 else symbols[0],
            start=start,
            end=end,
            interval="5m",
            auto_adjust=True,
            group_by="ticker",
            threads=True,
            progress=False,
        )
    except Exception:
        return {}
    if downloaded is None or getattr(downloaded, "empty", True):
        return {}
    return split_download(downloaded, symbols)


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

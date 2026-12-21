"""Último cierre y precio de una hora concreta para la simulación."""

from __future__ import annotations

from datetime import datetime, time, timedelta

import pandas as pd
import yfinance as yf

from warrenia.data.yahoo import HistoryCache, download_batch, split_download
from warrenia.domain.calendar import NY, as_ny, expected_last_session, trim_to_last_close
from warrenia.indicators.ta import sma, wilder_rsi
from warrenia.paths import cache_dir
from warrenia.simulation.isin import Listing, resolve_order_symbol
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


def prepare_purchase(
    orders: list[tuple[str, float]],
    moment: datetime | None = None,
    currency: str = "USD",
) -> tuple[list[tuple[str, float]], dict[str, ImportedQuote], list[str]]:
    """Traduce los ISIN a la divisa pedida y descarga el precio de cada compra."""
    resolved: list[tuple[str, float]] = []
    notes: list[str] = []
    chosen: dict[str, Listing] = {}
    for symbol, amount in orders:
        listing = resolve_order_symbol(symbol, currency)
        if listing is None:
            notes.append(f"{symbol} no tiene cotización en {currency}.")
            continue
        if listing.symbol != symbol:
            notes.append(f"{symbol} cotiza como {listing.symbol} ({listing.name}, {listing.currency}).")
        resolved.append((listing.symbol, amount))
        if listing.symbol != symbol or listing.name:
            chosen[listing.symbol] = listing
    quotes = download_purchase_quotes([symbol for symbol, _amount in resolved], moment)
    for symbol, listing in chosen.items():
        quote = quotes.get(symbol)
        if quote is None:
            continue
        quotes[symbol] = _with_listing(quote, listing)
    return resolved, quotes, notes


def prepare_stated_purchase(
    symbol: str,
    shares: float,
    price: float,
    moment: datetime,
    currency: str = "USD",
) -> tuple[list[tuple[str, float]], dict[str, ImportedQuote], list[str], dict[str, float]]:
    """Registra títulos y precio indicados. El ISIN se traduce a la divisa pedida."""
    listing = resolve_order_symbol(symbol, currency)
    if listing is None:
        return [], {}, [f"{symbol} no tiene cotización en {currency}."], {}
    notes: list[str] = []
    if listing.symbol != symbol:
        notes.append(f"{symbol} cotiza como {listing.symbol} ({listing.name}, {listing.currency}).")
    name = listing.name if listing.name and listing.name.upper() != listing.symbol.upper() else listing.symbol
    quote = ImportedQuote(
        symbol=listing.symbol,
        name=name,
        session_date=moment.date(),
        close=price,
        currency=listing.currency or "USD",
    )
    _remember([listing.symbol])
    return [(listing.symbol, shares * price)], {listing.symbol: quote}, notes, {listing.symbol: shares}


def _with_listing(quote: ImportedQuote, listing: Listing) -> ImportedQuote:
    name = listing.name if listing.name and listing.name.upper() != quote.symbol.upper() else quote.name
    return ImportedQuote(
        symbol=quote.symbol,
        name=name,
        session_date=quote.session_date,
        close=quote.close,
        sma_200=quote.sma_200,
        rsi_14=quote.rsi_14,
        change_pct=quote.change_pct,
        currency=listing.currency or quote.currency or "USD",
    )


def _remember(symbols: list[str]) -> None:
    """Deja el histórico diario en caché para que la gráfica exista al momento de comprar."""
    if not symbols:
        return
    _store_history(download_batch(symbols))


def _store_history(frames: dict[str, pd.DataFrame]) -> None:
    cache = HistoryCache(cache_dir())
    for symbol, frame in frames.items():
        if frame is None or frame.empty:
            continue
        try:
            cache.write(symbol, frame)
        except (OSError, ValueError, KeyError):
            continue


def history_is_current(frame: pd.DataFrame | None, now: datetime | None = None) -> bool:
    """Hay recorrido guardado y no se ha quedado varios días atrás."""
    if frame is None or frame.empty:
        return False
    last = pd.Timestamp(frame.index[-1]).date()
    return (expected_last_session(now) - last).days <= 3


def symbols_missing_history(symbols: list[str], now: datetime | None = None) -> list[str]:
    cache = HistoryCache(cache_dir())
    missing: list[str] = []
    for symbol in symbols:
        if not history_is_current(cache.read(symbol), now):
            missing.append(symbol)
    return missing


def store_missing_histories(symbols: list[str], now: datetime | None = None) -> None:
    """Descarga el diario de las compras que aún no tienen recorrido en caché."""
    missing = symbols_missing_history(symbols, now)
    if missing:
        _store_history(download_batch(missing))


def cached_closes(
    symbols: list[str],
    currencies: dict[str, str] | None = None,
) -> dict[str, ImportedQuote]:
    """Último cierre ya guardado, para valorar la compra antes del refresco del mercado."""
    cache = HistoryCache(cache_dir())
    frames: dict[str, pd.DataFrame] = {}
    for symbol in symbols:
        frame = cache.read(symbol)
        if frame is not None and not frame.empty:
            frames[symbol] = frame
    quotes = closes_from_frames(frames)
    if not currencies:
        return quotes
    stamped: dict[str, ImportedQuote] = {}
    for symbol, quote in quotes.items():
        unit = currencies.get(symbol) or quote.currency
        if not unit or unit == quote.currency:
            stamped[symbol] = quote
            continue
        stamped[symbol] = ImportedQuote(
            symbol=quote.symbol,
            name=quote.name,
            session_date=quote.session_date,
            close=quote.close,
            sma_200=quote.sma_200,
            rsi_14=quote.rsi_14,
            change_pct=quote.change_pct,
            currency=unit,
        )
    return stamped


def download_purchase_quotes(
    symbols: list[str],
    moment: datetime | None = None,
) -> dict[str, ImportedQuote]:
    if not symbols:
        return {}
    frames = download_batch(symbols)
    _store_history(frames)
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

"""Histórico diario de Yahoo Finance y caché por símbolo."""

from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import polars as pl
import yfinance as yf

from warrenia.domain.calendar import history_covers_session, trim_to_last_close

class HistoryCache:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)

    def path_for(self, symbol: str) -> Path:
        safe = symbol.replace("/", "-").replace("\\", "-")
        return self.directory / f"{safe}.parquet"

    def read(self, symbol: str) -> pd.DataFrame | None:
        path = self.path_for(symbol)
        if not path.exists():
            return None
        try:
            table = pl.read_parquet(path)
            data = table.to_dict(as_series=False)
            frame = pd.DataFrame(
                {
                    "open": data["open"],
                    "high": data["high"],
                    "low": data["low"],
                    "close": data["close"],
                    "volume": data["volume"],
                },
                index=pd.to_datetime(data["session"]),
            )
        except (OSError, ValueError, KeyError, pl.exceptions.PolarsError):
            return None
        return normalize_history(frame)

    def write(self, symbol: str, frame: pd.DataFrame) -> None:
        sessions = [pd.Timestamp(value).strftime("%Y-%m-%d") for value in frame.index]
        table = pl.DataFrame(
            {
                "session": sessions,
                "open": frame["open"].to_numpy(dtype="float64"),
                "high": frame["high"].to_numpy(dtype="float64"),
                "low": frame["low"].to_numpy(dtype="float64"),
                "close": frame["close"].to_numpy(dtype="float64"),
                "volume": frame["volume"].to_numpy(dtype="float64"),
            }
        )
        table.write_parquet(self.path_for(symbol))


def normalize_history(frame: pd.DataFrame) -> pd.DataFrame | None:
    if frame is None or frame.empty:
        return None
    working = frame.copy()
    if isinstance(working.columns, pd.MultiIndex):
        working.columns = working.columns.get_level_values(-1)
    lookup = {str(column).strip().lower(): column for column in working.columns}
    if not {"high", "low", "close", "volume"} <= set(lookup):
        return None
    out = pd.DataFrame(
        {
            "open": pd.to_numeric(working[lookup.get("open", lookup["close"])], errors="coerce"),
            "high": pd.to_numeric(working[lookup["high"]], errors="coerce"),
            "low": pd.to_numeric(working[lookup["low"]], errors="coerce"),
            "close": pd.to_numeric(working[lookup["close"]], errors="coerce"),
            "volume": pd.to_numeric(working[lookup["volume"]], errors="coerce"),
        },
        index=pd.to_datetime(working.index),
    )
    out = out.dropna(subset=["high", "low", "close", "volume"])
    if out.empty:
        return None
    return out


def split_download(downloaded: pd.DataFrame, symbols: list[str]) -> dict[str, pd.DataFrame]:
    """Acepta el MultiIndex de yfinance tanto por ticker como por campo."""
    if downloaded is None or downloaded.empty:
        return {}
    if not isinstance(downloaded.columns, pd.MultiIndex):
        if len(symbols) != 1:
            return {}
        frame = normalize_history(downloaded)
        return {} if frame is None else {symbols[0]: frame}
    symbol_set = set(symbols)
    ticker_level = None
    for level in range(downloaded.columns.nlevels):
        values = {str(value) for value in downloaded.columns.get_level_values(level)}
        if symbol_set & values:
            ticker_level = level
            break
    if ticker_level is None:
        if len(symbols) != 1:
            return {}
        frame = normalize_history(downloaded)
        return {} if frame is None else {symbols[0]: frame}
    frames: dict[str, pd.DataFrame] = {}
    for symbol in symbols:
        if symbol not in set(downloaded.columns.get_level_values(ticker_level)):
            continue
        part = downloaded.xs(symbol, axis=1, level=ticker_level)
        frame = normalize_history(part)
        if frame is not None and not frame.empty:
            frames[symbol] = frame
    return frames


def download_batch(symbols: list[str]) -> dict[str, pd.DataFrame]:
    if not symbols:
        return {}
    downloaded: pd.DataFrame | None = None
    for attempt in range(3):
        try:
            downloaded = yf.download(
                tickers=symbols if len(symbols) > 1 else symbols[0],
                period="2y",
                interval="1d",
                auto_adjust=True,
                group_by="ticker",
                threads=True,
                progress=False,
            )
            if downloaded is None or downloaded.empty:
                raise RuntimeError("histórico vacío")
            break
        except Exception:
            downloaded = None
            time.sleep(1.2 * (attempt + 1))
    frames = {} if downloaded is None else split_download(downloaded, symbols)
    if frames or len(symbols) == 1:
        return frames
    middle = max(1, len(symbols) // 2)
    left = download_batch(symbols[:middle])
    right = download_batch(symbols[middle:])
    return {**left, **right}


def fetch_market_caps(symbols: list[str]) -> dict[str, float | None]:
    caps: dict[str, float | None] = {}
    if not symbols:
        return caps
    from concurrent.futures import ThreadPoolExecutor

    def one(symbol: str) -> tuple[str, float | None]:
        try:
            info = yf.Ticker(symbol).fast_info
            raw = getattr(info, "market_cap", None)
            if raw is None and hasattr(info, "get"):
                raw = info.get("marketCap") or info.get("market_cap")
            value = float(raw) if raw else None
            if value is not None and value <= 0:
                value = None
            return symbol, value
        except Exception:
            return symbol, None

    with ThreadPoolExecutor(max_workers=6) as pool:
        for symbol, value in pool.map(one, symbols):
            caps[symbol] = value
    return caps


def load_histories(
    symbols: list[str],
    cache: HistoryCache,
    now: datetime,
    batch_size: int,
    on_ready,
    on_log,
) -> None:
    """Entrega históricos ya recortados a la última sesión cerrada, por lotes."""
    total = len(symbols)
    completed = 0
    pending: list[str] = []
    cached: dict[str, pd.DataFrame] = {}
    for symbol in symbols:
        stored = cache.read(symbol)
        if stored is None:
            pending.append(symbol)
            continue
        trimmed = trim_to_last_close(stored, now)
        if history_covers_session(trimmed, now):
            cached[symbol] = trimmed
        else:
            pending.append(symbol)
    on_log(f"Caché vigente: {len(cached)}. Por descargar: {len(pending)}.")
    cached_symbols = list(cached)
    for start in range(0, len(cached_symbols), batch_size):
        chunk_symbols = cached_symbols[start : start + batch_size]
        chunk = {symbol: cached[symbol] for symbol in chunk_symbols}
        completed += len(chunk_symbols)
        on_ready(chunk, completed, total)
    for start in range(0, len(pending), batch_size):
        chunk_symbols = pending[start : start + batch_size]
        downloaded = download_batch(chunk_symbols)
        ready: dict[str, pd.DataFrame] = {}
        for symbol in chunk_symbols:
            frame = downloaded.get(symbol)
            if frame is None:
                on_log(f"{symbol}: sin histórico")
                continue
            trimmed = trim_to_last_close(frame, now)
            if trimmed.empty:
                on_log(f"{symbol}: histórico vacío tras el cierre")
                continue
            try:
                cache.write(symbol, trimmed)
            except (OSError, ValueError, pl.exceptions.PolarsError) as exc:
                on_log(f"{symbol}: no se pudo guardar la caché ({exc})")
            ready[symbol] = trimmed
        completed += len(chunk_symbols)
        on_ready(ready, completed, total)
        if start + batch_size < len(pending):
            time.sleep(0.4)

"""Convierte un histórico diario en una fila de la hoja."""

from __future__ import annotations

import numpy as np
import pandas as pd

from warrenia.domain.calendar import MIN_BARS
from warrenia.domain.models import EarningsEvent, Listing, ScreenRow
from warrenia.indicators.ta import (
    atr,
    average_dollar_volume,
    average_volume,
    daily_range_pct,
    macd,
    relative_volume,
    sma,
    wilder_rsi,
)


def build_snapshot(
    listing: Listing,
    frame: pd.DataFrame,
    earnings: EarningsEvent | None,
    min_dollar_volume: float,
) -> ScreenRow | None:
    if listing.market_cap is None or len(frame) < MIN_BARS:
        return None
    close = frame["close"].to_numpy(dtype=float)
    high = frame["high"].to_numpy(dtype=float)
    low = frame["low"].to_numpy(dtype=float)
    volume = frame["volume"].to_numpy(dtype=float)
    if not np.isfinite(close[-1]) or close[-1] <= 0:
        return None
    dollar_volume = average_dollar_volume(close, volume, 20)
    if dollar_volume < min_dollar_volume:
        return None
    try:
        rel_volume = relative_volume(volume, 20)
        macd_line, macd_signal, macd_histogram = macd(close)
        atr_14 = atr(high, low, close, 14)
        range_pct = daily_range_pct(float(high[-1]), float(low[-1]), float(close[-1]))
    except ValueError:
        return None
    session = pd.Timestamp(frame.index[-1]).date()
    return ScreenRow(
        symbol=listing.symbol,
        name=listing.name,
        market=listing.market_label,
        session_date=session,
        close=round(float(close[-1]), 4),
        sma_20=round(sma(close, 20), 4),
        sma_50=round(sma(close, 50), 4),
        sma_200=round(sma(close, 200), 4),
        rsi_14=round(wilder_rsi(close, 14), 2),
        rsi_2=round(wilder_rsi(close, 2), 2),
        macd=round(macd_line, 4),
        macd_signal=round(macd_signal, 4),
        macd_histogram=round(macd_histogram, 4),
        atr_14=round(atr_14, 4),
        daily_range_pct=round(range_pct, 2),
        volume=round(float(volume[-1]), 0),
        avg_volume_20=round(average_volume(volume, 20), 0),
        avg_dollar_volume_20=round(dollar_volume, 2),
        relative_volume=round(rel_volume, 2),
        market_cap=float(listing.market_cap),
        earnings_within_7d=earnings is not None,
        earnings_date=None if earnings is None else earnings.when,
        earnings_timing="" if earnings is None else earnings.timing,
    )

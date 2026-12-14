"""Indicadores con una serie fija y con el suavizado exponencial de pandas."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from warrenia.indicators.ta import (
    atr,
    average_dollar_volume,
    daily_range_pct,
    macd,
    relative_volume,
    sma,
    wilder_rsi,
)


def test_sma_of_one_through_twenty() -> None:
    values = np.arange(1, 21, dtype=float)
    assert sma(values, 20) == 10.5


def test_wilder_rsi_on_a_short_series() -> None:
    # Medias de Wilder a mano: tras [1, 1, -1, 2] el RSI(2) queda en 83.3333.
    close = np.array([10, 11, 12, 11, 13], dtype=float)
    assert round(wilder_rsi(close, 2), 4) == 83.3333


def test_atr_wilder_on_four_bars() -> None:
    high = np.array([10, 12, 11, 13], dtype=float)
    low = np.array([8, 9, 10, 11], dtype=float)
    close = np.array([9, 11, 10.5, 12], dtype=float)
    assert atr(high, low, close, 2) == 2.25


def test_relative_volume_uses_the_previous_sessions() -> None:
    volume = np.array([10, 10, 10, 30], dtype=float)
    assert relative_volume(volume, 3) == 3.0


def test_daily_range_and_dollar_volume() -> None:
    assert daily_range_pct(12, 10, 10) == 20.0
    close = np.array([1, 2], dtype=float)
    volume = np.array([10, 10], dtype=float)
    assert average_dollar_volume(close, volume, 2) == 15.0


def test_macd_matches_adjust_false_ema() -> None:
    close = np.linspace(50, 80, 40)
    line, signal, histogram = macd(close)
    series = pd.Series(close)
    expected_line = series.ewm(span=12, adjust=False).mean() - series.ewm(span=26, adjust=False).mean()
    expected_signal = expected_line.ewm(span=9, adjust=False).mean()
    assert line == pytest.approx(float(expected_line.iloc[-1]))
    assert signal == pytest.approx(float(expected_signal.iloc[-1]))
    assert histogram == pytest.approx(line - signal)

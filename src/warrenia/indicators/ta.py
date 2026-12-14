"""Indicadores de cierre. RSI y ATR usan el suavizado de Wilder."""

from __future__ import annotations

import numpy as np

MIN_BARS = 200


def sma(values: np.ndarray, period: int) -> float:
    if len(values) < period:
        raise ValueError(f"hacen falta {period} cierres para la SMA")
    return float(np.mean(values[-period:]))


def wilder_rsi(close: np.ndarray, period: int) -> float:
    if len(close) < period + 1:
        raise ValueError(f"hacen falta {period + 1} cierres para el RSI")
    deltas = np.diff(close.astype(float))
    gains = np.clip(deltas, 0, None)
    losses = np.clip(-deltas, 0, None)
    avg_gain = float(np.mean(gains[:period]))
    avg_loss = float(np.mean(losses[:period]))
    for index in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + float(gains[index])) / period
        avg_loss = (avg_loss * (period - 1) + float(losses[index])) / period
    if avg_loss == 0:
        return 100.0
    relative_strength = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + relative_strength))


def ema(values: np.ndarray, span: int) -> np.ndarray:
    alpha = 2.0 / (span + 1.0)
    out = np.empty(len(values), dtype=float)
    out[0] = float(values[0])
    for index in range(1, len(values)):
        out[index] = alpha * float(values[index]) + (1.0 - alpha) * out[index - 1]
    return out


def macd(
    close: np.ndarray,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> tuple[float, float, float]:
    if len(close) < slow:
        raise ValueError(f"hacen falta {slow} cierres para el MACD")
    series = close.astype(float)
    line = ema(series, fast) - ema(series, slow)
    signal_line = ema(line, signal)
    histogram = line - signal_line
    return float(line[-1]), float(signal_line[-1]), float(histogram[-1])


def atr(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int = 14) -> float:
    if len(close) < period + 1:
        raise ValueError(f"hacen falta {period + 1} velas para el ATR")
    high_f = high.astype(float)
    low_f = low.astype(float)
    close_f = close.astype(float)
    previous = close_f[:-1]
    true_range = np.maximum(
        high_f[1:] - low_f[1:],
        np.maximum(np.abs(high_f[1:] - previous), np.abs(low_f[1:] - previous)),
    )
    average = float(np.mean(true_range[:period]))
    for index in range(period, len(true_range)):
        average = (average * (period - 1) + float(true_range[index])) / period
    return average


def daily_range_pct(high: float, low: float, close: float) -> float:
    if close == 0:
        raise ValueError("el cierre no puede ser cero")
    return (high - low) / close * 100.0


def average_volume(volume: np.ndarray, lookback: int = 20) -> float:
    if len(volume) < lookback:
        raise ValueError(f"hacen falta {lookback} sesiones de volumen")
    return float(np.mean(volume[-lookback:]))


def average_dollar_volume(close: np.ndarray, volume: np.ndarray, lookback: int = 20) -> float:
    if len(close) < lookback or len(volume) < lookback:
        raise ValueError(f"hacen falta {lookback} sesiones para el volumen en dólares")
    traded = close[-lookback:].astype(float) * volume[-lookback:].astype(float)
    return float(np.mean(traded))


def relative_volume(volume: np.ndarray, lookback: int = 20) -> float:
    """Volumen de la sesión partido por la media de las sesiones anteriores."""
    if len(volume) < lookback + 1:
        raise ValueError(f"hacen falta {lookback + 1} sesiones para el relative volume")
    base = float(np.mean(volume[-(lookback + 1) : -1]))
    if base == 0:
        raise ValueError("la media de volumen anterior es cero")
    return float(volume[-1] / base)

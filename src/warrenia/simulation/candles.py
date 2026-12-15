"""Velas de una compra: duración de la vela y rango visible."""

from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd
import yfinance as yf

from warrenia.data.yahoo import HistoryCache, split_download
from warrenia.domain.calendar import as_ny, expected_last_session
from warrenia.paths import cache_dir

INTERVALS = (("5m", "5 min"), ("1h", "1 hora"), ("1d", "1 día"), ("1wk", "1 sem"))
OVERVIEWS = (
    ("1h", "1mo"),
    ("1d", "6mo"),
    ("1d", "1y"),
    ("1wk", "5y"),
)
RANGES = (
    ("actual", "Actual"),
    ("1d", "1 día"),
    ("5d", "5 días"),
    ("1w", "1 sem"),
    ("1mo", "1 mes"),
    ("6mo", "6 meses"),
    ("1y", "1 año"),
    ("5y", "5 años"),
)
_FIVE_MINUTE_RANGES = {"actual", "1d", "5d", "1w", "1mo"}
_HOURLY_RANGES = {"actual", "1d", "5d", "1w", "1mo", "6mo", "1y"}
_INTRADAY_LIMIT = timedelta(days=59)
_HOURLY_LIMIT = timedelta(days=729)
_CANDLE_MINUTES = {"5m": 5, "1h": 60}
_SPANS = {
    "1d": timedelta(days=1),
    "5d": timedelta(days=5),
    "1w": timedelta(days=7),
    "1mo": timedelta(days=31),
    "6mo": timedelta(days=183),
    "1y": timedelta(days=366),
    "5y": timedelta(days=366 * 5),
}


def range_allowed(interval: str, range_id: str) -> bool:
    """Yahoo limita las velas intradía: 5 minutos a 60 días y 1 hora a dos años."""
    if interval == "5m":
        return range_id in _FIVE_MINUTE_RANGES
    if interval == "1h":
        return range_id in _HOURLY_RANGES
    return True


def longest_allowed(interval: str) -> str:
    allowed = [key for key, _label in RANGES if range_allowed(interval, key)]
    return allowed[-1] if allowed else "1d"


def overview_label(interval: str, range_id: str) -> str:
    """Etiqueta corta de una vista fija, por ejemplo «1 hora · 1 mes»."""
    return f"{dict(INTERVALS)[interval]} · {dict(RANGES)[range_id]}"


def default_interval(bought_at: datetime | None, moment: datetime | None = None) -> str:
    """Duración inicial según lo que dura el rango Actual."""
    current = as_ny(moment or datetime.now().astimezone())
    start = window_start("actual", current, bought_at)
    age = current - start
    if age < timedelta(days=5):
        return "5m"
    if age < timedelta(days=31):
        return "1h"
    return "1d"


def window_start(range_id: str, moment: datetime, bought_at: datetime | None) -> datetime:
    """Inicio del rango, en hora de Nueva York."""
    current = as_ny(moment)
    if range_id == "actual":
        if bought_at is None:
            return current - timedelta(days=1)
        return as_ny(bought_at)
    return current - _SPANS[range_id]


def load_candles(
    symbol: str,
    interval: str,
    range_id: str,
    bought_at: datetime | None,
    moment: datetime | None = None,
) -> tuple[pd.DataFrame, str]:
    """Velas OHLC del símbolo y una nota si el histórico de 5 minutos se recortó."""
    current = as_ny(moment or datetime.now().astimezone())
    start = window_start(range_id, current, bought_at)
    note = ""
    if interval in _CANDLE_MINUTES:
        limit = _INTRADAY_LIMIT if interval == "5m" else _HOURLY_LIMIT
        oldest = current - limit
        if start < oldest:
            start = oldest
            note = (
                "Las velas de 5 minutos solo cubren los últimos 59 días."
                if interval == "5m"
                else "Las velas de 1 hora solo cubren los últimos dos años."
            )
        frame = _download(symbol, start, current + timedelta(minutes=10), interval)
    else:
        frame = _daily(symbol, start, current)
        if interval == "1wk":
            frame = to_weekly(frame)
    return _since(frame, start, interval), note


def range_change(
    frame: pd.DataFrame,
    range_id: str,
    buy_price: float | None,
    current_price: float | None,
) -> tuple[float, float] | None:
    """Diferencia del precio de la acción en el rango, y su porcentaje."""
    if frame is None or frame.empty:
        return None
    start = float(frame["open"].iloc[0])
    if range_id == "actual" and buy_price:
        start = float(buy_price)
    end = float(current_price) if current_price else float(frame["close"].iloc[-1])
    if start == 0:
        return None
    diff = end - start
    return diff, diff / start * 100


def axis_marks(index: pd.DatetimeIndex, range_id: str, interval: str) -> list[tuple[int, str]]:
    """Fechas del eje, elegidas según el rango visible."""
    if index is None or len(index) == 0:
        return []
    stamps = pd.DatetimeIndex(pd.to_datetime(index))
    if stamps.tz is not None:
        stamps = stamps.tz_convert("America/New_York")
    kind = _axis_kind(stamps, range_id, interval)
    if kind == "time":
        return _time_marks(stamps)
    if kind == "month":
        return _boundary_marks(stamps, "month", "%m/%Y")
    if kind == "year":
        return _boundary_marks(stamps, "year", "%Y")
    return _boundary_marks(stamps, "day", "%d/%m")


def to_weekly(frame: pd.DataFrame) -> pd.DataFrame:
    if frame is None or frame.empty:
        return frame
    weekly = (
        frame.resample("W-FRI")
        .agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
        .dropna(subset=["open", "high", "low", "close"])
    )
    return weekly


def _daily(symbol: str, start: datetime, end: datetime) -> pd.DataFrame:
    cached = HistoryCache(cache_dir()).read(symbol)
    if _covers(cached, start) and _reaches(cached, end):
        return cached
    fresh = _download(symbol, start - timedelta(days=7), end + timedelta(days=1), "1d")
    if not fresh.empty:
        return fresh
    return cached if cached is not None else pd.DataFrame()


def _reaches(frame: pd.DataFrame | None, end: datetime) -> bool:
    """La caché llega hasta la última sesión que ya debería existir."""
    if frame is None or frame.empty:
        return False
    last = pd.Timestamp(frame.index[-1])
    if last.tzinfo is not None:
        last = last.tz_convert("America/New_York").tz_localize(None)
    return last.normalize() >= pd.Timestamp(expected_last_session(end))


def _covers(frame: pd.DataFrame | None, start: datetime) -> bool:
    if frame is None or frame.empty:
        return False
    first = pd.Timestamp(frame.index[0])
    if first.tzinfo is not None:
        first = first.tz_convert("America/New_York").tz_localize(None)
    return first.normalize() <= pd.Timestamp(as_ny(start)).tz_localize(None).normalize()


def _download(symbol: str, start: datetime, end: datetime, interval: str) -> pd.DataFrame:
    try:
        downloaded = yf.download(
            tickers=symbol,
            start=as_ny(start),
            end=as_ny(end),
            interval=interval,
            auto_adjust=True,
            progress=False,
            threads=False,
        )
    except Exception:
        return pd.DataFrame()
    frames = split_download(downloaded, [symbol])
    frame = frames.get(symbol)
    return pd.DataFrame() if frame is None or frame.empty else _as_ny(frame)


def _as_ny(frame: pd.DataFrame) -> pd.DataFrame:
    index = pd.to_datetime(frame.index)
    if getattr(index, "tz", None) is None:
        try:
            index = index.tz_localize("America/New_York", ambiguous="infer", nonexistent="shift_forward")
        except Exception:
            index = index.tz_localize("America/New_York", ambiguous=False, nonexistent="shift_forward")
    else:
        index = index.tz_convert("America/New_York")
    out = frame.copy()
    out.index = index
    return out.sort_index()


def _since(frame: pd.DataFrame, start: datetime, interval: str) -> pd.DataFrame:
    if frame is None or frame.empty:
        return pd.DataFrame()
    stamp = pd.Timestamp(as_ny(start))
    index = frame.index
    if interval in _CANDLE_MINUTES:
        if getattr(index, "tz", None) is None:
            stamp = stamp.tz_localize(None)
        else:
            stamp = stamp.tz_convert(index.tz)
        width = pd.Timedelta(minutes=_CANDLE_MINUTES[interval])
        return frame[index + width > stamp]
    day = stamp.tz_localize(None).normalize()
    dates = index.tz_convert("America/New_York").tz_localize(None) if getattr(index, "tz", None) else index
    return frame[pd.DatetimeIndex(dates).normalize() >= day]


def _axis_kind(stamps: pd.DatetimeIndex, range_id: str, interval: str) -> str:
    span_days = (stamps[-1] - stamps[0]).total_seconds() / 86400 if len(stamps) > 1 else 0
    intraday = interval in _CANDLE_MINUTES
    if range_id == "5y" or (range_id == "actual" and span_days >= 366 * 2):
        return "year"
    if range_id in {"6mo", "1y"} or (range_id == "actual" and span_days >= 40):
        return "month"
    if intraday and (range_id == "1d" or (range_id == "actual" and span_days < 2)):
        return "time"
    return "day"


def _time_marks(stamps: pd.DatetimeIndex) -> list[tuple[int, str]]:
    count = len(stamps)
    step = max(1, count // 4)
    picks = list(range(0, count, step))
    if picks[-1] != count - 1:
        picks.append(count - 1)
    marks: list[tuple[int, str]] = []
    previous = None
    for index in picks:
        moment = stamps[index]
        if previous != moment.date():
            text = moment.strftime("%d/%m %H:%M")
            previous = moment.date()
        else:
            text = moment.strftime("%H:%M")
        marks.append((index, text))
    return marks


def _boundary_marks(stamps: pd.DatetimeIndex, unit: str, fmt: str) -> list[tuple[int, str]]:
    marks: list[tuple[int, str]] = []
    previous = None
    for index, moment in enumerate(stamps):
        if unit == "year":
            key = moment.year
        elif unit == "month":
            key = (moment.year, moment.month)
        else:
            key = moment.date()
        if key == previous:
            continue
        marks.append((int(index), moment.strftime(fmt)))
        previous = key
    return marks or [(0, stamps[0].strftime(fmt))]

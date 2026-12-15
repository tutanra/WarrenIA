"""Duración y rango de las velas, sin red."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pandas as pd

from warrenia.domain.calendar import NY
from warrenia.simulation.candles import (
    OVERVIEWS,
    _download,
    _since,
    axis_marks,
    default_interval,
    overview_label,
    range_allowed,
    range_change,
    to_weekly,
    window_start,
)


def test_actual_starts_at_the_purchase_and_fixed_ranges_count_back_from_now() -> None:
    bought = datetime(2026, 12, 11, 16, 0, tzinfo=NY)
    moment = datetime(2026, 12, 15, 8, 0, tzinfo=NY)
    assert window_start("actual", moment, bought) == bought
    assert window_start("1d", moment, bought) == moment - timedelta(days=1)
    assert window_start("5y", moment, None) == moment - timedelta(days=366 * 5)


def test_overview_views_cover_the_long_horizons() -> None:
    assert OVERVIEWS == (
        ("1h", "1mo"),
        ("1d", "6mo"),
        ("1d", "1y"),
        ("1wk", "5y"),
    )
    assert [overview_label(interval, range_id) for interval, range_id in OVERVIEWS] == [
        "1 hora · 1 mes",
        "1 día · 6 meses",
        "1 día · 1 año",
        "1 sem · 5 años",
    ]
    for interval, range_id in OVERVIEWS:
        assert range_allowed(interval, range_id)


def test_five_minute_candles_stop_at_one_month() -> None:
    assert range_allowed("5m", "actual")
    assert range_allowed("5m", "1mo")
    assert not range_allowed("5m", "6mo")
    assert not range_allowed("5m", "1y")
    assert not range_allowed("5m", "5y")
    assert range_allowed("1d", "5y")
    assert range_allowed("1wk", "6mo")


def test_weekly_candle_uses_the_friday_close() -> None:
    index = pd.bdate_range("2026-12-07", periods=5)
    frame = pd.DataFrame(
        {
            "open": [1, 2, 3, 4, 5],
            "high": [2, 3, 4, 5, 6],
            "low": [0.5, 1.5, 2.5, 3.5, 4.5],
            "close": [1.5, 2.5, 3.5, 4.5, 5.5],
            "volume": [10, 10, 10, 10, 10],
        },
        index=index,
    )
    weekly = to_weekly(frame)
    assert len(weekly) == 1
    assert weekly.index[0].date() == date(2026, 12, 11)
    assert weekly["open"].iloc[0] == 1
    assert weekly["high"].iloc[0] == 6
    assert weekly["low"].iloc[0] == 0.5
    assert weekly["close"].iloc[0] == 5.5
    assert weekly["volume"].iloc[0] == 50


def test_daily_range_keeps_the_session_of_the_purchase() -> None:
    frame = _bars(["2026-12-10", "2026-12-11", "2026-12-12"])
    start = datetime(2026, 12, 11, 16, 0, tzinfo=NY)
    kept = _since(frame, start, "1d")
    assert [stamp.date() for stamp in kept.index] == [date(2026, 12, 11), date(2026, 12, 12)]


def test_five_minute_range_keeps_the_candle_that_contains_the_purchase() -> None:
    index = pd.to_datetime(["2026-12-11 10:00", "2026-12-11 10:05"]).tz_localize(NY)
    frame = _bars(index)
    during = datetime(2026, 12, 11, 10, 2, tzinfo=NY)
    assert len(_since(frame, during, "5m")) == 2
    after = datetime(2026, 12, 11, 10, 6, tzinfo=NY)
    kept = _since(frame, after, "5m")
    assert len(kept) == 1
    assert kept.index[0].hour == 10
    assert kept.index[0].minute == 5


def test_hourly_reaches_one_year_and_not_five() -> None:
    assert range_allowed("1h", "1y")
    assert range_allowed("1h", "6mo")
    assert not range_allowed("1h", "5y")
    assert range_allowed("1d", "5y")


def test_default_duration_follows_how_long_actual_is() -> None:
    now = datetime(2026, 12, 15, 8, tzinfo=NY)
    assert default_interval(now - timedelta(days=2), now) == "5m"
    assert default_interval(now - timedelta(days=4, hours=23), now) == "5m"
    assert default_interval(now - timedelta(days=5), now) == "1h"
    assert default_interval(now - timedelta(days=20), now) == "1h"
    assert default_interval(now - timedelta(days=31), now) == "1d"
    assert default_interval(now - timedelta(days=400), now) == "1d"


def test_axis_dates_follow_the_range() -> None:
    intraday = pd.date_range("2026-12-14 09:30", periods=12, freq="5min", tz=NY)
    times = axis_marks(intraday, "1d", "5m")
    assert times[0][1].endswith("09:30")
    assert any(":" in label and "/" not in label for _index, label in times[1:])
    days = pd.bdate_range("2026-12-01", periods=10)
    assert all("/" in label and ":" not in label for _index, label in axis_marks(days, "1mo", "1d"))
    year = pd.bdate_range("2026-01-02", "2026-12-14")
    months = axis_marks(year, "1y", "1d")
    assert months[0][1] == "01/2026"
    assert months[-1][1] == "12/2026"
    years = pd.bdate_range("2022-01-03", "2026-12-14")
    assert [label for _index, label in axis_marks(years, "5y", "1wk")] == ["2022", "2023", "2024", "2025", "2026"]


def test_range_change_uses_the_purchase_on_actual_and_the_open_otherwise() -> None:
    frame = _bars(["2026-12-11", "2026-12-14"])
    assert range_change(frame, "actual", buy_price=10, current_price=12) == (2, 20)
    diff, percent = range_change(frame, "1y", buy_price=10, current_price=12)
    assert diff == 12 - 1
    assert percent == (12 - 1) / 1 * 100


def test_download_reads_the_ticker_column_level(monkeypatch) -> None:
    index = pd.to_datetime(["2026-12-14 09:30"]).tz_localize(NY)
    columns = pd.MultiIndex.from_product([["Open", "High", "Low", "Close", "Volume"], ["MRK"]])
    raw = pd.DataFrame([[1.0, 2.0, 0.5, 1.5, 10.0]], index=index, columns=columns)
    monkeypatch.setattr("warrenia.simulation.candles.yf.download", lambda **_kwargs: raw)
    frame = _download(
        "MRK",
        datetime(2026, 12, 14, 9, 0, tzinfo=NY),
        datetime(2026, 12, 14, 16, 0, tzinfo=NY),
        "5m",
    )
    assert len(frame) == 1
    assert float(frame["close"].iloc[0]) == 1.5


def _bars(index) -> pd.DataFrame:
    stamps = pd.DatetimeIndex(pd.to_datetime(index))
    closes = list(range(1, len(stamps) + 1))
    return pd.DataFrame(
        {
            "open": closes,
            "high": closes,
            "low": closes,
            "close": closes,
            "volume": [1_000] * len(closes),
        },
        index=stamps,
    )

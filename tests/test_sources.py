"""Calendario de cierre, parsers y composición del universo."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from warrenia.data.dow import clean_symbol, parse_component_table
from warrenia.data.nasdaq100 import parse_nasdaq100_table
from warrenia.data.nasdaq import parse_market_cap, timing_label
from warrenia.data.yahoo import HistoryCache, split_download
from warrenia.domain.calendar import expected_last_session, trim_to_last_close
from warrenia.domain.models import Listing, ScreenCriteria
from warrenia.pipeline.universe import assemble_universe

NY = ZoneInfo("America/New_York")


def test_expected_session_skips_an_open_monday_and_the_weekend() -> None:
    monday_morning = datetime(2026, 12, 14, 10, 0, tzinfo=NY)
    monday_after_close = datetime(2026, 12, 14, 16, 5, tzinfo=NY)
    saturday = datetime(2026, 12, 12, 12, 0, tzinfo=NY)
    assert expected_last_session(monday_morning).isoformat() == "2026-12-11"
    assert expected_last_session(monday_after_close).isoformat() == "2026-12-14"
    assert expected_last_session(saturday).isoformat() == "2026-12-11"


def test_trim_drops_the_bar_of_a_session_still_open() -> None:
    index = pd.to_datetime(["2026-12-11", "2026-12-14"])
    frame = pd.DataFrame(
        {
            "open": [10, 99],
            "high": [11, 100],
            "low": [9, 98],
            "close": [10.5, 99],
            "volume": [1_000, 1_000],
        },
        index=index,
    )
    trimmed = trim_to_last_close(frame, datetime(2026, 12, 14, 10, 0, tzinfo=NY))
    assert list(trimmed["close"]) == [10.5]
    kept = trim_to_last_close(frame, datetime(2026, 12, 14, 16, 30, tzinfo=NY))
    assert list(kept["close"]) == [10.5, 99]


def test_market_cap_and_earnings_timing_parsers() -> None:
    assert parse_market_cap("4,918,416,997,900") == 4_918_416_997_900
    assert parse_market_cap("$190,301,733,000") == 190_301_733_000
    assert parse_market_cap("N/A") is None
    assert timing_label("time-pre-market") == "Antes de la apertura"
    assert timing_label("time-after-hours") == "Tras el cierre"
    assert timing_label("time-not-supplied") == "Sin hora"


def test_dow_symbol_cleanup_and_table() -> None:
    assert clean_symbol("NYSE: BRK.B") == "BRK-B"
    assert clean_symbol("AAPL[1]") == "AAPL"
    table = pd.DataFrame(
        {
            "Company": ["Apple", "Visa"],
            "Symbol": ["AAPL", "NYSE: V"],
        }
    )
    assert parse_component_table([table]) == [("AAPL", "Apple"), ("V", "Visa")]


def test_nasdaq100_table_prefers_the_component_list() -> None:
    components = pd.DataFrame(
        {
            "Company": ["Apple", "Costco"],
            "Ticker": ["AAPL", "COST"],
        }
    )
    short = pd.DataFrame({"Symbol": ["ZZ"], "Company": ["Tiny"]})
    assert parse_nasdaq100_table([short, components]) == [("AAPL", "Apple"), ("COST", "Costco")]


def test_universe_merges_a_name_present_in_both_markets() -> None:
    nasdaq = [
        Listing("AAPL", "Apple Inc.", 3_000_000_000_000, True, False),
        Listing("COST", "Costco", 400_000_000_000, True, False),
    ]
    dow = [("AAPL", "Apple"), ("JPM", "JPMorgan")]
    merged = assemble_universe(nasdaq, dow, ScreenCriteria())
    by_symbol = {item.symbol: item for item in merged}
    assert by_symbol["AAPL"].market_label == "Dow Jones, Nasdaq"
    assert by_symbol["AAPL"].market_cap == 3_000_000_000_000
    assert by_symbol["JPM"].market_label == "Dow Jones"
    assert by_symbol["COST"].market_label == "Nasdaq"


def test_history_cache_roundtrip(tmp_path) -> None:
    index = pd.bdate_range("2024-01-02", periods=5)
    frame = pd.DataFrame(
        {
            "open": [1, 2, 3, 4, 5],
            "high": [2, 3, 4, 5, 6],
            "low": [0.5, 1.5, 2.5, 3.5, 4.5],
            "close": [1.5, 2.5, 3.5, 4.5, 5.5],
            "volume": [100, 110, 120, 130, 140],
        },
        index=index,
    )
    cache = HistoryCache(tmp_path)
    cache.write("AAPL", frame)
    loaded = cache.read("AAPL")
    assert loaded is not None
    assert list(loaded["close"]) == [1.5, 2.5, 3.5, 4.5, 5.5]
    assert pd.Timestamp(loaded.index[-1]).date().isoformat() == "2024-01-08"


def test_split_download_accepts_either_column_orientation() -> None:
    index = pd.bdate_range("2024-01-02", periods=2)
    values = [
        [1, 2, 0.5, 1.5, 100],
        [1.1, 2.1, 0.6, 1.6, 110],
    ]
    by_ticker = pd.DataFrame(
        values,
        index=index,
        columns=pd.MultiIndex.from_product([["AAPL"], ["Open", "High", "Low", "Close", "Volume"]]),
    )
    by_field = pd.DataFrame(
        values,
        index=index,
        columns=pd.MultiIndex.from_product([["Open", "High", "Low", "Close", "Volume"], ["MSFT"]]),
    )
    apple = split_download(by_ticker, ["AAPL"])["AAPL"]
    microsoft = split_download(by_field, ["MSFT"])["MSFT"]
    assert list(apple["close"]) == [1.5, 1.6]
    assert list(microsoft["volume"]) == [100, 110]


def test_development_data_stays_in_the_project() -> None:
    from warrenia.paths import app_root, work_root

    assert work_root() == app_root()
    assert (app_root() / "pyproject.toml").exists()

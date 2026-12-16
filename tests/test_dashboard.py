"""Mapa de temperatura, cotizaciones guardadas y menú Dashboard."""

from __future__ import annotations

import os
from datetime import datetime
from zoneinfo import ZoneInfo

from warrenia.dashboard.heat import heat_rgb
from warrenia.dashboard.model import (
    IndexLevel,
    MarketBook,
    MarketQuote,
    assemble_book,
    cap_weighted_change,
    clean_company_name,
    index_from_yahoo,
    parse_percent,
    parse_screener_row,
)
from warrenia.dashboard.store import load_market_book, save_market_book
from warrenia.dashboard.treemap import treemap


def test_treemap_area_follows_market_cap() -> None:
    rects = treemap([1, 1, 2], 100, 100)
    areas = [rect.width * rect.height for rect in rects]
    assert abs(sum(areas) - 10_000) < 1
    assert areas[2] > areas[0]
    assert abs(areas[0] - areas[1]) < 1


def test_heat_is_green_for_a_gain_and_red_for_a_loss() -> None:
    flat = heat_rgb(0)
    gain = heat_rgb(3)
    loss = heat_rgb(-3)
    assert gain[1] > flat[1]
    assert loss[0] > flat[0]
    assert gain != loss


def test_screener_row_becomes_a_nasdaq_quote() -> None:
    quote = parse_screener_row(
        {
            "symbol": "aapl",
            "name": "Apple Inc. Common Stock",
            "lastsale": "$338.45",
            "pctchange": "-0.873%",
            "marketCap": "4,918,416,997,900",
        }
    )
    assert quote is not None
    assert quote.symbol == "AAPL"
    assert quote.name == "Apple Inc."
    assert clean_company_name(
        "Plains All American Pipeline, L.P. Common Units representing Limited Partner Interests",
        "PAA",
    ) == "Plains All American Pipeline, L.P."
    assert clean_company_name("Merck & Company, Inc. Common Stock (new)", "MRK") == "Merck & Company, Inc."
    assert quote.price == 338.45
    assert quote.change_pct == -0.873
    assert quote.market_cap == 4_918_416_997_900
    assert quote.markets == frozenset({"nasdaq"})
    assert parse_percent("+1.25%") == 1.25


def test_dow_name_missing_from_nasdaq_uses_the_supplement() -> None:
    rows = [
        {
            "symbol": "AAPL",
            "name": "Apple Inc. Common Stock",
            "lastsale": "$100",
            "pctchange": "1%",
            "marketCap": "1000",
        }
    ]
    jpm = MarketQuote("JPM", "JPMorgan", 200, -1.5, 500, frozenset())
    book = assemble_book(rows, [("AAPL", "Apple"), ("JPM", "JPMorgan")], {"JPM": jpm}, _now())
    assert book.quotes["AAPL"].markets == frozenset({"nasdaq", "dow"})
    assert book.quotes["JPM"].markets == frozenset({"dow"})
    assert "nasdaq" not in book.quotes["JPM"].markets


def test_nasdaq_100_membership_is_separate_from_the_broad_list() -> None:
    rows = [
        {
            "symbol": "AAPL",
            "name": "Apple Inc. Common Stock",
            "lastsale": "$100",
            "pctchange": "1%",
            "marketCap": "1000",
        },
        {
            "symbol": "SBLK",
            "name": "Star Bulk",
            "lastsale": "$20",
            "pctchange": "-1%",
            "marketCap": "500",
        },
    ]
    outside = MarketQuote("JPM", "JPMorgan", 200, -1.5, 500, frozenset())
    book = assemble_book(
        rows,
        [("AAPL", "Apple"), ("JPM", "JPMorgan")],
        {"JPM": outside},
        _now(),
        [("AAPL", "Apple")],
    )
    assert book.quotes["AAPL"].markets == frozenset({"nasdaq", "dow", "nasdaq100"})
    assert book.quotes["SBLK"].markets == frozenset({"nasdaq"})
    assert "nasdaq100" not in book.quotes["JPM"].markets


def test_live_quote_replaces_the_stale_screener_price() -> None:
    rows = [
        {
            "symbol": "SBLK",
            "name": "Star Bulk Carriers Corp.",
            "lastsale": "$27.11",
            "pctchange": "0%",
            "marketCap": "2000000000",
        }
    ]
    live = MarketQuote("SBLK", "Star Bulk", 26.88, -0.85, 0, frozenset())
    book = assemble_book(rows, [], {"SBLK": live}, _now())
    quote = book.quotes["SBLK"]
    assert quote.price == 26.88
    assert quote.change_pct == -0.85
    assert quote.market_cap == 2_000_000_000
    assert quote.markets == frozenset({"nasdaq"})


def test_nasdaq_temperature_uses_the_nasdaq_100_level() -> None:
    from warrenia.dashboard.fetch import INDEX_SYMBOLS

    assert INDEX_SYMBOLS["nasdaq"] == "^NDX"
    assert INDEX_SYMBOLS["dow"] == "^DJI"


def test_yahoo_index_keeps_level_and_day_change() -> None:
    level = index_from_yahoo(
        {
            "chart": {
                "result": [
                    {"meta": {"regularMarketPrice": 48117.33, "regularMarketChangePercent": -0.788}},
                ]
            }
        }
    )
    assert level == IndexLevel(48117.33, -0.788)
    assert index_from_yahoo({}) is None
    assert index_from_yahoo({"chart": {"result": [{"meta": {"regularMarketPrice": "N/A"}}]}}) is None


def test_cap_weighted_change_uses_the_larger_company() -> None:
    small = MarketQuote("S", "Small", 10, 10, 100, frozenset({"dow"}))
    large = MarketQuote("L", "Large", 10, -10, 300, frozenset({"dow"}))
    assert cap_weighted_change([small, large]) == -5


def test_pulse_counts_green_and_red_and_where_the_capital_sits() -> None:
    from warrenia.dashboard.model import market_pulse

    quotes = [
        MarketQuote("UP1", "Up", 10, 1, 100, frozenset({"nasdaq"})),
        MarketQuote("UP2", "Up", 10, 5, 100, frozenset({"nasdaq"})),
        MarketQuote("DOWN", "Down", 10, -2, 300, frozenset({"nasdaq"})),
        MarketQuote("FLAT", "Flat", 10, 0, 0, frozenset({"nasdaq"})),
    ]
    pulse = market_pulse(quotes)
    assert (pulse.rising_pct, pulse.falling_pct, pulse.flat_pct) == (50, 25, 25)
    assert pulse.rising_pct + pulse.falling_pct + pulse.flat_pct == 100
    assert pulse.cap_rising_pct == 40
    assert pulse.median_change == 0.5
    assert pulse.leader is not None and pulse.leader.symbol == "UP2"
    assert pulse.laggard is not None and pulse.laggard.symbol == "DOWN"


def test_chart_keeps_the_two_hundred_largest() -> None:
    from warrenia.dashboard.model import largest_quotes

    quotes = [
        MarketQuote(f"T{index}", f"T{index}", 10, 0, index, frozenset({"nasdaq"}))
        for index in range(1, 221)
    ]
    shown = largest_quotes(quotes)
    assert len(shown) == 200
    assert shown[0].symbol == "T220"
    assert shown[-1].symbol == "T21"
    assert largest_quotes(quotes[:30]) == sorted(quotes[:30], key=lambda quote: quote.market_cap, reverse=True)


def test_market_book_roundtrip(tmp_path) -> None:
    quote = MarketQuote("MSFT", "Microsoft", 400.5, 0.4, 3_000_000_000_000, frozenset({"nasdaq", "dow"}))
    from warrenia.dashboard.model import MarketBook

    book = MarketBook(updated_at=_now(), quotes={"MSFT": quote})
    path = tmp_path / "mercado.json"
    save_market_book(book, path)
    loaded = load_market_book(path)
    assert loaded is not None
    assert loaded.quotes["MSFT"].price == 400.5
    assert loaded.quotes["MSFT"].markets == frozenset({"dow", "nasdaq"})
    assert loaded.indexes == {}
    saved = MarketBook(
        updated_at=_now(),
        quotes={"MSFT": quote},
        indexes={"dow": IndexLevel(48117.33, -0.79), "nasdaq": IndexLevel(23316.9, 0.03)},
    )
    save_market_book(saved, path)
    again = load_market_book(path)
    assert again is not None
    assert again.indexes["dow"] == IndexLevel(48117.33, -0.79)
    assert again.indexes["nasdaq"].price == 23316.9


def test_index_level_sits_left_of_its_change() -> None:
    import pytest

    pytest.importorskip("PyQt6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication

    from warrenia.ui.dashboard_page import DashboardPage

    app = QApplication.instance() or QApplication([])
    page = DashboardPage()
    quote = MarketQuote("AAPL", "Apple", 100, 1.5, 1_000, frozenset({"dow", "nasdaq"}))
    page.set_book(MarketBook(updated_at=_now(), quotes={"AAPL": quote}))
    assert page.dow_level.isHidden()
    assert page.dow_change.text() == "+1.50%"
    page.set_book(
        MarketBook(
            updated_at=_now(),
            quotes={"AAPL": quote},
            indexes={"dow": IndexLevel(48117.33, -0.79), "nasdaq": IndexLevel(23316.9, 0.03)},
        )
    )
    assert page.dow_level.text() == "48,117.33"
    assert page.dow_change.text() == "-0.79%"
    assert page.nasdaq_level.text() == "23,316.90"
    assert page.nasdaq_change.text() == "+0.03%"
    header = page.dow_level.parentWidget().layout().itemAt(0).layout()
    shown = [header.itemAt(index).widget() for index in range(header.count())]
    assert shown.index(page.dow_level) < shown.index(page.dow_change)
    assert page.nasdaq_title.text() == "Nasdaq 100"
    member = MarketQuote("AAPL", "Apple", 100, 1.5, 5_000, frozenset({"nasdaq", "nasdaq100"}))
    other = MarketQuote("SBLK", "Star", 20, -1, 4_000, frozenset({"nasdaq"}))
    page.set_book(MarketBook(updated_at=_now(), quotes={"AAPL": member, "SBLK": other}))
    assert [quote.symbol for quote in page.nasdaq_map._quotes] == ["AAPL"]
    page.close()
    app.processEvents()


def test_window_opens_on_the_dashboard() -> None:
    import pytest

    pytest.importorskip("PyQt6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication

    from warrenia.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    assert window.dashboard_nav.text() == "Dashboard"
    assert window.stack.currentWidget() is window.dashboard
    assert window.refresh_button.toolTip().startswith("Actualizar")
    assert window._market_timer is None
    assert not hasattr(window.simulation, "status_button")
    assert "Nueva York" in window.dashboard.ny_clock.text()
    assert "Local" in window.dashboard.local_clock.text()
    window._show_page("export")
    assert window.stack.currentIndex() == 1
    window._show_page("simulation")
    assert window.stack.currentWidget() is window.simulation
    assert window.simulation.buy_button.text() == "Comprar"
    window.close()
    app.processEvents()


def _now() -> datetime:
    return datetime(2026, 12, 14, 11, 0, tzinfo=ZoneInfo("America/New_York"))

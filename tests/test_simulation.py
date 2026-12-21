"""Selección de tickers, compra y valoración contra una hoja importada."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd

from warrenia.domain.calendar import NY
from warrenia.simulation.course import closes_since_buy, position_course, sample_course
from warrenia.simulation.market import quotes_as_of
from warrenia.simulation.orders import parse_one_symbol, parse_orders
from warrenia.simulation.portfolio import Portfolio, load_portfolio, save_portfolio
from warrenia.simulation.sheet import ImportedQuote, load_quotes
from warrenia.simulation.when import price_as_of


def test_position_course_appends_the_live_price_and_keeps_the_recent_path() -> None:
    course = position_course([10, 11, 12], buy_price=10, current=12.4, limit=60)
    assert course == [10, 11, 12, 12.4]
    trimmed = position_course([1, 2, 3, 4], buy_price=1, current=4, limit=2)
    assert trimmed == [1, 4]
    assert sample_course([1, 2, 3, 4, 5], 3) == [1, 3, 5]
    assert position_course([], buy_price=20, current=18) == [20, 18]


def test_closes_since_buy_keeps_the_path_after_the_purchase() -> None:
    frame = _bars(
        ["2026-12-04", "2026-12-07", "2026-12-08", "2026-12-09"],
        [10.0, 11.0, 10.5, 12.0],
    )
    assert closes_since_buy(frame, date(2026, 12, 7)) == [11.0, 10.5, 12.0]
    assert closes_since_buy(None, date(2026, 12, 7)) == []
    short = _bars(["2026-12-09"], [12.0])
    assert closes_since_buy(short, date(2026, 12, 9)) == [12.0]


def test_price_before_the_close_uses_the_previous_session() -> None:
    frame = _bars(["2026-12-10", "2026-12-11"], [10.0, 12.0])
    morning = datetime(2026, 12, 11, 10, 30, tzinfo=NY)
    assert price_as_of(frame, morning) == (date(2026, 12, 10), 10.0)
    after = datetime(2026, 12, 11, 16, 5, tzinfo=NY)
    assert price_as_of(frame, after) == (date(2026, 12, 11), 12.0)


def test_intraday_price_matches_the_chosen_minute() -> None:
    frame = _bars(["2026-12-11 10:25", "2026-12-11 10:30", "2026-12-11 10:35"], [1.0, 2.0, 3.0])
    moment = datetime(2026, 12, 11, 10, 32, tzinfo=NY)
    assert price_as_of(frame, moment) == (date(2026, 12, 11), 2.0)
    daily = _bars(["2026-12-10", "2026-12-11"], [9.0, 8.0])
    quote = quotes_as_of({"AAPL": daily}, moment, {"AAPL": frame})["AAPL"]
    assert quote.close == 2.0
    assert quote.session_date == date(2026, 12, 11)


def test_purchase_remembers_the_clock_and_old_files_assume_the_close(tmp_path) -> None:
    when = datetime(2026, 12, 11, 11, 30, tzinfo=ZoneInfo("Europe/Madrid"))
    portfolio = Portfolio()
    quote = {"AAPL": ImportedQuote("AAPL", "Apple", date(2026, 12, 11), 100)}
    notes = portfolio.buy([("AAPL", 100)], quote, bought_at=when)
    assert "Orden:" in notes[0]
    assert portfolio.positions["AAPL"].buy_at == when
    later = datetime(2026, 12, 18, 15, 0, tzinfo=ZoneInfo("Europe/Madrid"))
    portfolio.buy([("AAPL", 50)], {"AAPL": ImportedQuote("AAPL", "Apple", date(2026, 12, 18), 110)}, bought_at=later)
    assert portfolio.positions["AAPL"].buy_at == when
    path = tmp_path / "posiciones.json"
    save_portfolio(portfolio, path)
    assert load_portfolio(path).positions["AAPL"].buy_at == when
    legacy = tmp_path / "viejo.json"
    legacy.write_text(
        '{"positions":[{"symbol":"AAPL","name":"Apple","contribution":100,'
        '"shares":1,"buy_price":100,"buy_session":"2026-12-11"}]}',
        encoding="utf-8",
    )
    restored = load_portfolio(legacy).positions["AAPL"]
    assert restored.buy_at.astimezone(NY).hour == 16
    assert restored.buy_at.date() == date(2026, 12, 11)


def _bars(index: list[str], closes: list[float]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "open": closes,
            "high": closes,
            "low": closes,
            "close": closes,
            "volume": [1_000] * len(closes),
        },
        index=pd.to_datetime(index),
    )


def test_parse_one_ticker_many_tickers_and_inline_amounts() -> None:
    assert parse_orders("aapl", 1500) == [("AAPL", 1500)]
    assert parse_orders("AAPL, MSFT", 800) == [("AAPL", 800), ("MSFT", 800)]
    assert parse_orders("AAPL:1500, MSFT:800", 1) == [("AAPL", 1500.0), ("MSFT", 800.0)]
    assert parse_orders("IE00B4ND3602", 1000) == [("IE00B4ND3602", 1000)]
    assert parse_one_symbol("ie00b4nd3602") == "IE00B4ND3602"


def test_buy_uses_imported_close_and_status_uses_a_later_sheet(tmp_path) -> None:
    sheet = tmp_path / "cierre.csv"
    sheet.write_text(
        "simbolo,nombre,fecha_sesion,cierre,sma_200,rsi_14\n"
        "AAPL,Apple,2026-12-11,100,90,40\n"
        "MSFT,Microsoft,2026-12-11,200,210,55\n",
        encoding="utf-8",
    )
    quotes = load_quotes(sheet)
    portfolio = Portfolio()
    notes = portfolio.buy(parse_orders("AAPL, MSFT:500", 1000), quotes)
    assert "AAPL comprado a 100.00 USD." in notes
    valued = portfolio.valuate(quotes)
    assert valued[0].result == 0
    assert valued[0].shares == 10
    assert "por encima" in valued[0].situation
    assert "por debajo" in valued[1].situation

    later = {
        "AAPL": ImportedQuote("AAPL", "Apple", date(2026, 12, 18), 110, 90, 48),
        "MSFT": ImportedQuote("MSFT", "Microsoft", date(2026, 12, 18), 180, 210, 42),
    }
    marked = {row.symbol: row for row in portfolio.valuate(later)}
    assert marked["AAPL"].market_value == 1100
    assert marked["AAPL"].result == 100
    assert marked["AAPL"].result_pct == 10
    assert marked["MSFT"].result == -50

    path = tmp_path / "posiciones.json"
    save_portfolio(portfolio, path)
    restored = load_portfolio(path)
    assert restored.positions["AAPL"].buy_price == 100
    assert restored.positions["MSFT"].contribution == 500


def test_revise_replaces_the_lot_and_remove_drops_it() -> None:
    portfolio = Portfolio()
    portfolio.buy(
        [("AAPL", 1000)],
        {"AAPL": ImportedQuote("AAPL", "Apple", date(2026, 12, 11), 100)},
    )
    portfolio.revise("AAPL", 4, 50, datetime(2026, 12, 12, 15, 30, tzinfo=NY))
    position = portfolio.positions["AAPL"]
    assert position.shares == 4
    assert position.buy_price == 50
    assert position.contribution == 200
    assert position.name == "Apple"
    assert position.buy_session == date(2026, 12, 12)
    assert portfolio.remove("AAPL")
    assert portfolio.positions == {}
    assert not portfolio.remove("AAPL")


def test_second_purchase_averages_the_price() -> None:
    portfolio = Portfolio()
    first = {"AAPL": ImportedQuote("AAPL", "Apple", date(2026, 12, 11), 100)}
    second = {"AAPL": ImportedQuote("AAPL", "Apple", date(2026, 12, 18), 200)}
    portfolio.buy([("AAPL", 100)], first)
    portfolio.buy([("AAPL", 200)], second)
    position = portfolio.positions["AAPL"]
    assert position.contribution == 300
    assert position.shares == 2
    assert position.buy_price == 150
    assert position.buy_session == date(2026, 12, 11)


def test_company_name_replaces_the_ticker() -> None:
    portfolio = Portfolio()
    portfolio.buy([("AAPL", 100)], {"AAPL": ImportedQuote("AAPL", "AAPL", date(2026, 12, 11), 100)})
    assert portfolio.positions["AAPL"].name == "AAPL"
    quote = ImportedQuote("AAPL", "Apple Inc.", date(2026, 12, 14), 110)
    assert portfolio.adopt_names({"AAPL": quote})
    assert portfolio.positions["AAPL"].name == "Apple Inc."
    assert portfolio.valuate({"AAPL": quote})[0].name == "Apple Inc."
    portfolio.buy([("AAPL", 50)], {"AAPL": ImportedQuote("AAPL", "AAPL", date(2026, 12, 14), 110)})
    assert portfolio.positions["AAPL"].name == "Apple Inc."


def test_missing_ticker_is_reported_and_not_bought() -> None:
    portfolio = Portfolio()
    notes = portfolio.buy([("ZZZZ", 100)], {})
    assert notes == ["ZZZZ no tiene último cierre descargable."]
    assert portfolio.positions == {}


def test_last_close_ignores_the_session_still_open() -> None:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    import numpy as np

    from warrenia.simulation.market import closes_from_frames

    index = pd.bdate_range(end="2026-12-11", periods=20)
    close = np.linspace(100, 120, 20)
    frame = pd.DataFrame(
        {
            "open": close,
            "high": close + 1,
            "low": close - 1,
            "close": close,
            "volume": np.full(20, 1_000),
        },
        index=index,
    )
    monday = pd.DataFrame(
        {"open": [999.0], "high": [1000.0], "low": [998.0], "close": [999.0], "volume": [1_000]},
        index=pd.to_datetime(["2026-12-14"]),
    )
    frame = pd.concat([frame, monday])
    now = datetime(2026, 12, 14, 10, 0, tzinfo=ZoneInfo("America/New_York"))
    quote = closes_from_frames({"AAPL": frame}, now)["AAPL"]
    assert quote.session_date.isoformat() == "2026-12-11"
    assert quote.close == 120


def test_excel_import_reads_the_screener_columns(tmp_path) -> None:
    frame = pd.DataFrame(
        {
            "simbolo": ["NKE"],
            "nombre": ["Nike"],
            "fecha_sesion": ["2026-12-11"],
            "cierre": [34.16],
            "sma_200": [40],
            "rsi_14": [42.8],
        }
    )
    path = tmp_path / "cierre.xlsx"
    frame.to_excel(path, index=False)
    quote = load_quotes(path)["NKE"]
    assert quote.close == 34.16
    assert quote.session_date == date(2026, 12, 11)
    assert quote.sma_200 == 40

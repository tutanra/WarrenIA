"""Selección de tickers, compra y valoración contra una hoja importada."""

from __future__ import annotations

from datetime import date

import pandas as pd

from warrenia.simulation.orders import parse_orders
from warrenia.simulation.portfolio import Portfolio, load_portfolio, save_portfolio
from warrenia.simulation.sheet import ImportedQuote, load_quotes


def test_parse_one_ticker_many_tickers_and_inline_amounts() -> None:
    assert parse_orders("aapl", 1500) == [("AAPL", 1500)]
    assert parse_orders("AAPL, MSFT", 800) == [("AAPL", 800), ("MSFT", 800)]
    assert parse_orders("AAPL:1500, MSFT:800", 1) == [("AAPL", 1500.0), ("MSFT", 800.0)]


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

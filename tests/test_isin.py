"""ISIN de ETC y fondos: se elige la cotización en dólares y se puede guardar la simulación."""

from __future__ import annotations

import json
from datetime import date, datetime

import pandas as pd

from warrenia.simulation.isin import Listing, choose_listing, is_isin, listings_from_figi, readable_name
from warrenia.simulation.market import (
    _store_history,
    cached_closes,
    prepare_purchase,
    prepare_stated_purchase,
    store_missing_histories,
    symbols_missing_history,
)
from warrenia.simulation.portfolio import Portfolio, load_portfolio, save_portfolio, summarize_results
from warrenia.simulation.sheet import ImportedQuote


def test_isin_shape_and_the_gold_etc() -> None:
    assert is_isin("IE00B4ND3602")
    assert is_isin(" ie00b4nd3602 ")
    assert not is_isin("AAPL")
    assert not is_isin("IE00B4ND360")


def test_gold_etc_prefers_the_dollar_london_line() -> None:
    chosen = choose_listing(
        [
            Listing("SGLN.L", "iShares Physical Gold ETC", "GBp", "LN"),
            Listing("PPFB.DE", "iShares Physical Gold ETC", "EUR", "GY"),
            Listing("PHYMF", "iShares Physical Gold ETC", "USD", "US"),
            Listing("IGLN.L", "iShares Physical Gold ETC", "USD", "LN"),
        ]
    )
    assert chosen is not None
    assert chosen.symbol == "IGLN.L"
    assert chosen.currency == "USD"


def test_gold_etc_in_euros_uses_the_london_euro_line() -> None:
    chosen = choose_listing(
        [
            Listing("SGLN.L", "iShares Physical Gold ETC", "GBp", "LN"),
            Listing("IGLN.L", "iShares Physical Gold ETC", "USD", "LN"),
            Listing("PPFB.DE", "iShares Physical Gold ETC", "EUR", "GY"),
            Listing("EGLN.L", "iShares Physical Gold ETC", "EUR", "LN"),
        ],
        "EUR",
    )
    assert chosen is not None
    assert chosen.symbol == "EGLN.L"
    assert chosen.currency == "EUR"


def test_figi_keeps_real_venues_and_a_readable_name() -> None:
    found = listings_from_figi(
        [
            {
                "data": [
                    {"ticker": "IGLN", "exchCode": "LN", "name": "ISHARES PHYSICAL GOLD ETC"},
                    {"ticker": "IGLN", "exchCode": "X2", "name": "ISHARES PHYSICAL GOLD ETC"},
                    {"ticker": "PPFB", "exchCode": "GY", "name": "ISHARES PHYSICAL GOLD ETC"},
                ]
            }
        ]
    )
    assert [item.symbol for item in found] == ["IGLN.L", "PPFB.DE"]
    assert readable_name("ISHARES PHYSICAL GOLD ETC") == "iShares Physical Gold ETC"
    assert found[0].name == "iShares Physical Gold ETC"


def test_prepare_purchase_rewrites_the_isin(monkeypatch) -> None:
    listing = Listing("IGLN.L", "iShares Physical Gold ETC", "USD", "LN")

    def resolve(token: str, currency: str = "USD") -> Listing:
        return listing if token == "IE00B4ND3602" else Listing(token, "", currency or "USD", "")

    quote = ImportedQuote("IGLN.L", "IGLN.L", date(2026, 12, 18), 71.32, None, None)
    monkeypatch.setattr("warrenia.simulation.market.resolve_order_symbol", resolve)
    monkeypatch.setattr(
        "warrenia.simulation.market.download_purchase_quotes",
        lambda symbols, moment=None: {"IGLN.L": quote} if "IGLN.L" in symbols else {},
    )
    orders, quotes, notes = prepare_purchase([("IE00B4ND3602", 1000)])
    assert orders == [("IGLN.L", 1000)]
    assert quotes["IGLN.L"].name == "iShares Physical Gold ETC"
    assert quotes["IGLN.L"].currency == "USD"
    assert "IGLN.L" in notes[0]


def test_stated_purchase_keeps_the_typed_shares_and_price(monkeypatch) -> None:
    listing = Listing("IGLN.L", "iShares Physical Gold ETC", "USD", "LN")
    monkeypatch.setattr(
        "warrenia.simulation.market.resolve_order_symbol",
        lambda _token, currency="USD": listing,
    )
    monkeypatch.setattr("warrenia.simulation.market._remember", lambda _symbols: None)
    orders, quotes, notes, shares = prepare_stated_purchase(
        "IE00B4ND3602",
        10,
        70,
        datetime(2026, 12, 18, 10, 30),
    )
    assert orders == [("IGLN.L", 700)]
    assert quotes["IGLN.L"].close == 70
    assert shares == {"IGLN.L": 10}
    assert "IGLN.L" in notes[0]
    portfolio = Portfolio()
    portfolio.buy(orders, quotes, shares_for=shares)
    position = portfolio.positions["IGLN.L"]
    assert position.shares == 10
    assert position.buy_price == 70
    assert position.contribution == 700
    assert position.name == "iShares Physical Gold ETC"
    assert position.currency == "USD"


def test_euro_purchase_is_not_valued_in_dollars() -> None:
    portfolio = Portfolio()
    portfolio.buy(
        [("EGLN.L", 15000.3)],
        {"EGLN.L": ImportedQuote("EGLN.L", "iShares Physical Gold ETC", date(2026, 12, 6), 67.97, currency="EUR")},
        shares_for={"EGLN.L": 220.69},
    )
    position = portfolio.positions["EGLN.L"]
    assert position.currency == "EUR"
    assert position.buy_price == 67.97
    valued = portfolio.valuate(
        {"EGLN.L": ImportedQuote("EGLN.L", "iShares Physical Gold ETC", date(2026, 12, 18), 66.5, currency="EUR")}
    )
    assert valued[0].currency == "EUR"
    assert valued[0].current_price == 66.5
    text, tone = summarize_results(valued)
    assert "EUR" in text
    assert "USD" not in text
    assert tone == valued[0].result
    mismatched = portfolio.valuate(
        {"EGLN.L": ImportedQuote("EGLN.L", "iShares Physical Gold ETC", date(2026, 12, 18), 71.3, currency="USD")}
    )
    assert mismatched[0].current_price is None


def test_gold_bought_without_currency_becomes_the_euro_listing(tmp_path) -> None:
    path = tmp_path / "posiciones.json"
    path.write_text(
        json.dumps(
            {
                "positions": [
                    {
                        "symbol": "IGLN.L",
                        "name": "iShares Physical Gold ETC",
                        "contribution": 15000.3,
                        "shares": 220.69,
                        "buy_price": 67.97,
                        "buy_session": "2026-12-06",
                        "buy_at": "2026-12-06T20:00:00+01:00",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    portfolio = load_portfolio(path)
    position = portfolio.positions["EGLN.L"]
    assert "IGLN.L" not in portfolio.positions
    assert position.currency == "EUR"
    assert position.shares == 220.69
    assert position.buy_price == 67.97
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["positions"][0]["symbol"] == "EGLN.L"
    assert saved["positions"][0]["currency"] == "EUR"


def test_missing_history_is_downloaded_for_the_course(tmp_path, monkeypatch) -> None:
    from datetime import datetime, timedelta

    from warrenia.domain.calendar import NY, expected_last_session

    monkeypatch.setattr("warrenia.simulation.market.cache_dir", lambda: tmp_path)
    last = expected_last_session()
    sessions = [last - timedelta(days=offset) for offset in (2, 1, 0)]
    frame = pd.DataFrame(
        {
            "open": [70.0, 71.0, 69.5],
            "high": [72.0, 73.0, 70.0],
            "low": [69.0, 70.0, 68.0],
            "close": [71.0, 71.5, 69.0],
            "volume": [10.0, 12.0, 11.0],
        },
        index=pd.to_datetime(sessions),
    )
    now = datetime(last.year, last.month, last.day, 17, 0, tzinfo=NY)

    def fake_download(symbols):
        assert symbols == ["EGLN.L"]
        return {"EGLN.L": frame}

    monkeypatch.setattr("warrenia.simulation.market.download_batch", fake_download)
    assert symbols_missing_history(["EGLN.L"], now) == ["EGLN.L"]
    store_missing_histories(["EGLN.L"], now)
    assert symbols_missing_history(["EGLN.L"], now) == []
    latest = cached_closes(["EGLN.L"])
    assert latest["EGLN.L"].close == 69.0


def test_stored_history_prices_the_new_position(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("warrenia.simulation.market.cache_dir", lambda: tmp_path)
    frame = pd.DataFrame(
        {
            "open": [70.0, 71.0],
            "high": [72.0, 73.0],
            "low": [69.0, 70.0],
            "close": [71.0, 71.5],
            "volume": [10.0, 12.0],
        },
        index=pd.to_datetime(["2026-12-11", "2026-12-14"]),
    )
    _store_history({"IGLN.L": frame})
    latest = cached_closes(["IGLN.L"])
    assert latest["IGLN.L"].close == 71.5


def test_a_missing_book_price_keeps_the_purchase_quote() -> None:
    from warrenia.ui.simulation_page import keep_position_quotes

    previous = {"IGLN.L": ImportedQuote("IGLN.L", "iShares Physical Gold ETC", date(2026, 12, 18), 71.5)}
    incoming = {"AAPL": ImportedQuote("AAPL", "Apple", date(2026, 12, 18), 100)}
    merged = keep_position_quotes(incoming, previous, ["AAPL", "IGLN.L"])
    assert merged["AAPL"].close == 100
    assert merged["IGLN.L"].close == 71.5


def test_import_file_replaces_the_saved_simulation(tmp_path) -> None:
    original = tmp_path / "posiciones.json"
    exported = tmp_path / "simulacion.json"
    portfolio = Portfolio()
    portfolio.buy(
        [("AAPL", 1000)],
        {"AAPL": ImportedQuote("AAPL", "Apple", date(2026, 12, 11), 100, None, None)},
    )
    save_portfolio(portfolio, exported)
    other = Portfolio()
    other.buy(
        [("MSFT", 500)],
        {"MSFT": ImportedQuote("MSFT", "Microsoft", date(2026, 12, 11), 200, None, None)},
    )
    save_portfolio(other, original)
    loaded = load_portfolio(exported)
    save_portfolio(loaded, original)
    stored = load_portfolio(original)
    assert list(stored.positions) == ["AAPL"]
    assert stored.positions["AAPL"].contribution == 1000


def test_yahoo_quote_reads_a_london_etc(monkeypatch) -> None:
    class Response:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "chart": {
                    "result": [
                        {
                            "meta": {
                                "regularMarketPrice": 71.32,
                                "regularMarketChangePercent": 0.4,
                                "shortName": "iShares Physical Gold",
                            }
                        }
                    ]
                }
            }

    monkeypatch.setattr("warrenia.dashboard.fetch.requests.get", lambda *args, **kwargs: Response())
    from warrenia.dashboard.fetch import _fetch_yahoo_quote

    quote = _fetch_yahoo_quote("IGLN.L")
    assert quote is not None
    assert quote.symbol == "IGLN.L"
    assert quote.price == 71.32
    assert quote.change_pct == 0.4

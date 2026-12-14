"""Pipeline con una fuente falsa: filtros, cierre y marca de resultados."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from warrenia.domain.models import EarningsEvent, Listing, PhaseId, PhaseUpdate, ScreenCriteria
from warrenia.pipeline.screen import ScreenPipeline

NY = ZoneInfo("America/New_York")
NOW = datetime(2026, 12, 14, 10, 0, tzinfo=NY)


def _history(volume: float, periods: int = 220) -> pd.DataFrame:
    index = pd.bdate_range(end="2026-12-11", periods=periods)
    close = np.linspace(100, 120, periods)
    frame = pd.DataFrame(
        {
            "open": close,
            "high": close + 1,
            "low": close - 1,
            "close": close,
            "volume": np.full(periods, volume),
        },
        index=index,
    )
    monday = pd.DataFrame(
        {
            "open": [999.0],
            "high": [1000.0],
            "low": [998.0],
            "close": [999.0],
            "volume": [volume],
        },
        index=pd.to_datetime(["2026-12-14"]),
    )
    return pd.concat([frame, monday])


class FakeProvider:
    def __init__(self) -> None:
        self.history_symbols: list[str] = []

    def nasdaq_listings(self):
        return [
            Listing("KEEP", "Keep Inc.", 3_000_000_000, True, False),
            Listing("THIN", "Thin Volume", 3_000_000_000, True, False),
            Listing("SMALL", "Small Cap", 500_000_000, True, False),
        ], "Last price as of Dec 11, 2026"

    def dow_components(self):
        return [("KEEP", "Keep"), ("DOWONLY", "Dow Only")], "wikipedia"

    def market_caps(self, symbols: list[str]):
        return {symbol: 8_000_000_000.0 for symbol in symbols}

    def earnings_between(self, start: date, end: date):
        event = EarningsEvent("KEEP", date(2026, 12, 16), "Tras el cierre")
        if start <= event.when <= end:
            return {event.symbol: event}
        return {}

    def histories(self, symbols, now, batch_size, on_ready, on_log):
        self.history_symbols = list(symbols)
        frames = {
            "KEEP": _history(50_000),
            "THIN": _history(10),
            "DOWONLY": _history(40_000),
        }
        ready = {symbol: frames[symbol] for symbol in symbols if symbol in frames}
        on_log("lote de prueba")
        on_ready(ready, len(symbols), len(symbols))


def test_pipeline_filters_marks_earnings_and_exports(tmp_path) -> None:
    provider = FakeProvider()
    events: list[object] = []
    result = ScreenPipeline(provider, tmp_path).run(
        ScreenCriteria(),
        on_event=events.append,
        now=NOW,
    )
    symbols = [row.symbol for row in result.rows]
    assert symbols == ["KEEP", "DOWONLY"]
    assert "SMALL" not in provider.history_symbols
    assert "THIN" in provider.history_symbols
    keep = result.rows[0]
    assert keep.market == "Dow Jones, Nasdaq"
    assert keep.session_date == date(2026, 12, 11)
    assert keep.close != 999
    assert keep.earnings_within_7d is True
    assert keep.earnings_date == date(2026, 12, 16)
    assert keep.earnings_timing == "Tras el cierre"
    assert result.rows[1].earnings_within_7d is False
    assert result.csv_path.exists()
    assert result.xlsx_path.exists()
    text = result.csv_path.read_text(encoding="utf-8-sig")
    assert "KEEP" in text
    assert "Sí" in text
    done = [event.phase for event in events if isinstance(event, PhaseUpdate) and event.status == "done"]
    assert done == list(PhaseId)

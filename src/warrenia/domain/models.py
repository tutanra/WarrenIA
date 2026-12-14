"""Modelos del screener, independientes de la fuente y de la ventana."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum
from pathlib import Path


class PhaseId(str, Enum):
    UNIVERSE = "universo"
    MARKET_CAP = "capitalizacion"
    HISTORY = "historico"
    INDICATORS = "indicadores"
    EARNINGS = "resultados"
    EXPORT = "exportacion"


PHASE_ORDER: tuple[PhaseId, ...] = (
    PhaseId.UNIVERSE,
    PhaseId.MARKET_CAP,
    PhaseId.HISTORY,
    PhaseId.INDICATORS,
    PhaseId.EARNINGS,
    PhaseId.EXPORT,
)

PHASE_LABELS: dict[PhaseId, str] = {
    PhaseId.UNIVERSE: "Universo",
    PhaseId.MARKET_CAP: "Capitalización",
    PhaseId.HISTORY: "Histórico",
    PhaseId.INDICATORS: "Indicadores",
    PhaseId.EARNINGS: "Resultados",
    PhaseId.EXPORT: "Exportación",
}


@dataclass(frozen=True)
class ScreenCriteria:
    include_dow: bool = True
    include_nasdaq: bool = True
    min_market_cap: float = 2_000_000_000
    min_avg_dollar_volume: float = 1_000_000
    earnings_days: int = 7
    batch_size: int = 100


@dataclass(frozen=True)
class Listing:
    symbol: str
    name: str
    market_cap: float | None
    on_nasdaq: bool
    on_dow: bool

    @property
    def market_label(self) -> str:
        if self.on_dow and self.on_nasdaq:
            return "Dow Jones, Nasdaq"
        if self.on_dow:
            return "Dow Jones"
        return "Nasdaq"


@dataclass(frozen=True)
class EarningsEvent:
    symbol: str
    when: date
    timing: str


@dataclass(frozen=True)
class ScreenRow:
    symbol: str
    name: str
    market: str
    session_date: date
    close: float
    sma_20: float
    sma_50: float
    sma_200: float
    rsi_14: float
    rsi_2: float
    macd: float
    macd_signal: float
    macd_histogram: float
    atr_14: float
    daily_range_pct: float
    volume: float
    avg_volume_20: float
    avg_dollar_volume_20: float
    relative_volume: float
    market_cap: float
    earnings_within_7d: bool
    earnings_date: date | None
    earnings_timing: str


@dataclass(frozen=True)
class PhaseUpdate:
    phase: PhaseId
    status: str
    entered: int | None = None
    kept: int | None = None
    elapsed_s: float | None = None
    detail: str = ""


@dataclass(frozen=True)
class ProgressUpdate:
    completed: int
    total: int
    detail: str = ""


@dataclass(frozen=True)
class LogUpdate:
    message: str


@dataclass(frozen=True)
class RowsUpdate:
    rows: list[ScreenRow]
    replace: bool = False


@dataclass(frozen=True)
class ScreenResult:
    rows: list[ScreenRow]
    csv_path: Path
    xlsx_path: Path
    session_date: date | None


PipelineEvent = PhaseUpdate | ProgressUpdate | LogUpdate | RowsUpdate

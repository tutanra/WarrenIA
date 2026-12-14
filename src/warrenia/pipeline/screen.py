"""Orquesta las fases del screener y emite el progreso."""

from __future__ import annotations

import time
from datetime import date, datetime
from pathlib import Path

from warrenia.data.provider import MarketDataProvider
from warrenia.domain.calendar import MIN_BARS, as_ny, earnings_span, expected_last_session, trim_to_last_close
from warrenia.domain.models import (
    EarningsEvent,
    Listing,
    PhaseId,
    PhaseUpdate,
    PipelineEvent,
    ProgressUpdate,
    LogUpdate,
    RowsUpdate,
    ScreenCriteria,
    ScreenResult,
    ScreenRow,
)
from warrenia.export.writers import write_sheet
from warrenia.indicators.snapshot import build_snapshot
from warrenia.pipeline.universe import assemble_universe


def _with_cap(listing: Listing, market_cap: float | None) -> Listing:
    return Listing(
        symbol=listing.symbol,
        name=listing.name,
        market_cap=market_cap,
        on_nasdaq=listing.on_nasdaq,
        on_dow=listing.on_dow,
    )


def apply_earnings(rows: list[ScreenRow], events: dict[str, EarningsEvent]) -> list[ScreenRow]:
    marked: list[ScreenRow] = []
    for row in rows:
        event = events.get(row.symbol)
        if event is None:
            marked.append(row)
            continue
        marked.append(
            ScreenRow(
                symbol=row.symbol,
                name=row.name,
                market=row.market,
                session_date=row.session_date,
                close=row.close,
                sma_20=row.sma_20,
                sma_50=row.sma_50,
                sma_200=row.sma_200,
                rsi_14=row.rsi_14,
                rsi_2=row.rsi_2,
                macd=row.macd,
                macd_signal=row.macd_signal,
                macd_histogram=row.macd_histogram,
                atr_14=row.atr_14,
                daily_range_pct=row.daily_range_pct,
                volume=row.volume,
                avg_volume_20=row.avg_volume_20,
                avg_dollar_volume_20=row.avg_dollar_volume_20,
                relative_volume=row.relative_volume,
                market_cap=row.market_cap,
                earnings_within_7d=True,
                earnings_date=event.when,
                earnings_timing=event.timing,
            )
        )
    return marked


def sort_rows(rows: list[ScreenRow]) -> list[ScreenRow]:
    return sorted(
        rows,
        key=lambda row: (
            not row.earnings_within_7d,
            row.earnings_date or date.max,
            row.symbol,
        ),
    )


class ScreenPipeline:
    def __init__(self, provider: MarketDataProvider, export_directory: Path) -> None:
        self.provider = provider
        self.export_directory = export_directory

    def run(
        self,
        criteria: ScreenCriteria,
        on_event,
        now: datetime | None = None,
    ) -> ScreenResult:
        moment = as_ny(now)
        current = PhaseId.UNIVERSE

        def emit(event: PipelineEvent) -> None:
            on_event(event)

        def fail(exc: Exception) -> None:
            emit(LogUpdate(f"Error: {exc}"))
            emit(PhaseUpdate(phase=current, status="error", detail=str(exc)))
            raise exc

        if not criteria.include_dow and not criteria.include_nasdaq:
            current = PhaseId.UNIVERSE
            fail(ValueError("Elige Dow Jones, Nasdaq o ambos."))

        try:
            listings = self._universe(criteria, emit)
        except Exception as exc:
            fail(exc)

        try:
            current = PhaseId.MARKET_CAP
            selected = self._market_cap(listings, criteria, emit)
        except Exception as exc:
            fail(exc)

        rows: list[ScreenRow] = []
        try:
            current = PhaseId.HISTORY
            rows = self._history_and_indicators(selected, criteria, moment, emit)
        except Exception as exc:
            emit(PhaseUpdate(phase=PhaseId.INDICATORS, status="error", detail="Sin indicadores"))
            fail(exc)

        try:
            current = PhaseId.EARNINGS
            rows = self._earnings(rows, criteria, moment, emit)
        except Exception as exc:
            fail(exc)

        try:
            current = PhaseId.EXPORT
            session = max((row.session_date for row in rows), default=expected_last_session(moment))
            started = time.perf_counter()
            emit(PhaseUpdate(phase=PhaseId.EXPORT, status="running", entered=len(rows)))
            csv_path, xlsx_path = write_sheet(rows, self.export_directory, session)
            elapsed = time.perf_counter() - started
            emit(
                PhaseUpdate(
                    phase=PhaseId.EXPORT,
                    status="done",
                    entered=len(rows),
                    kept=len(rows),
                    elapsed_s=elapsed,
                    detail=csv_path.name,
                )
            )
            emit(LogUpdate(f"CSV: {csv_path}"))
            emit(LogUpdate(f"Excel: {xlsx_path}"))
        except Exception as exc:
            fail(exc)

        marked = sum(1 for row in rows if row.earnings_within_7d)
        emit(LogUpdate(f"Hoja lista: {len(rows)} valores, {marked} con resultados en 7 días."))
        return ScreenResult(rows=rows, csv_path=csv_path, xlsx_path=xlsx_path, session_date=session)

    def _universe(self, criteria: ScreenCriteria, emit) -> list[Listing]:
        started = time.perf_counter()
        emit(PhaseUpdate(phase=PhaseId.UNIVERSE, status="running"))
        nasdaq: list[Listing] = []
        dow: list[tuple[str, str]] = []
        if criteria.include_nasdaq:
            nasdaq, as_of = self.provider.nasdaq_listings()
            note = f"Nasdaq: {len(nasdaq)} valores"
            if as_of:
                note = f"{note}. {as_of}"
            emit(LogUpdate(note))
        if criteria.include_dow:
            dow, source = self.provider.dow_components()
            origin = {
                "slickcharts": "Slickcharts",
                "wikipedia": "Wikipedia",
            }.get(source, "lista de reserva")
            emit(LogUpdate(f"Dow Jones: {len(dow)} componentes ({origin})."))
        listings = assemble_universe(nasdaq, dow, criteria)
        emit(
            PhaseUpdate(
                phase=PhaseId.UNIVERSE,
                status="done",
                entered=len(listings),
                kept=len(listings),
                elapsed_s=time.perf_counter() - started,
                detail=f"{len(listings)} símbolos",
            )
        )
        return listings

    def _market_cap(self, listings: list[Listing], criteria: ScreenCriteria, emit) -> list[Listing]:
        started = time.perf_counter()
        emit(PhaseUpdate(phase=PhaseId.MARKET_CAP, status="running", entered=len(listings)))
        missing = [item.symbol for item in listings if item.market_cap is None]
        caps = self.provider.market_caps(missing) if missing else {}
        if missing:
            emit(LogUpdate(f"Capitalización consultada para {len(missing)} símbolos fuera del screener."))
        filled: list[Listing] = []
        for item in listings:
            market_cap = item.market_cap if item.market_cap is not None else caps.get(item.symbol)
            filled.append(_with_cap(item, market_cap))
        kept = [
            item
            for item in filled
            if item.market_cap is not None and item.market_cap >= criteria.min_market_cap
        ]
        unknown = sum(1 for item in filled if item.market_cap is None)
        if unknown:
            emit(LogUpdate(f"{unknown} símbolos sin capitalización quedan fuera."))
        emit(
            PhaseUpdate(
                phase=PhaseId.MARKET_CAP,
                status="done",
                entered=len(listings),
                kept=len(kept),
                elapsed_s=time.perf_counter() - started,
                detail=f"mínimo {criteria.min_market_cap / 1_000_000_000:.1f} B",
            )
        )
        return kept

    def _history_and_indicators(self, selected, criteria, moment, emit) -> list[ScreenRow]:
        history_started = time.perf_counter()
        emit(PhaseUpdate(phase=PhaseId.HISTORY, status="running", entered=len(selected)))
        emit(PhaseUpdate(phase=PhaseId.INDICATORS, status="running"))
        by_symbol = {item.symbol: item for item in selected}
        rows: list[ScreenRow] = []
        with_history = 0
        if not selected:
            emit(ProgressUpdate(completed=0, total=0, detail="Sin símbolos tras el filtro"))
        else:
            def on_ready(frames, completed: int, total: int) -> None:
                nonlocal with_history
                emit(ProgressUpdate(completed=completed, total=total, detail=f"{completed} de {total} símbolos"))
                batch: list[ScreenRow] = []
                for symbol, frame in frames.items():
                    trimmed = trim_to_last_close(frame, moment)
                    if len(trimmed) < MIN_BARS:
                        emit(LogUpdate(f"{symbol}: histórico insuficiente para la SMA 200"))
                        continue
                    with_history += 1
                    row = build_snapshot(
                        by_symbol[symbol],
                        trimmed,
                        earnings=None,
                        min_dollar_volume=criteria.min_avg_dollar_volume,
                    )
                    if row is not None:
                        batch.append(row)
                if batch:
                    rows.extend(batch)
                    emit(RowsUpdate(rows=batch))

            self.provider.histories(
                list(by_symbol),
                moment,
                criteria.batch_size,
                on_ready,
                lambda message: emit(LogUpdate(message)),
            )
        history_elapsed = time.perf_counter() - history_started
        emit(
            PhaseUpdate(
                phase=PhaseId.HISTORY,
                status="done",
                entered=len(selected),
                kept=with_history,
                elapsed_s=history_elapsed,
                detail=f"{with_history} con histórico",
            )
        )
        emit(
            PhaseUpdate(
                phase=PhaseId.INDICATORS,
                status="done",
                entered=with_history,
                kept=len(rows),
                elapsed_s=history_elapsed,
                detail=f"volumen medio ≥ {criteria.min_avg_dollar_volume:,.0f} USD",
            )
        )
        return rows

    def _earnings(self, rows, criteria, moment, emit) -> list[ScreenRow]:
        started = time.perf_counter()
        emit(PhaseUpdate(phase=PhaseId.EARNINGS, status="running", entered=len(rows)))
        start, end = earnings_span(moment, criteria.earnings_days)
        try:
            events = self.provider.earnings_between(start, end)
        except Exception as exc:
            emit(LogUpdate(f"Calendario de resultados no disponible: {exc}"))
            events = {}
        updated = sort_rows(apply_earnings(rows, events))
        marked = sum(1 for row in updated if row.earnings_within_7d)
        emit(RowsUpdate(rows=updated, replace=True))
        emit(
            PhaseUpdate(
                phase=PhaseId.EARNINGS,
                status="done",
                entered=len(updated),
                kept=marked,
                elapsed_s=time.perf_counter() - started,
                detail=f"{marked} en los próximos {criteria.earnings_days} días",
            )
        )
        emit(LogUpdate(f"Calendario {start.isoformat()} a {end.isoformat()}: {len(events)} anuncios."))
        return updated

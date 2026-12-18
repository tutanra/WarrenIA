"""Lectura manual de una hoja exportada por el screener."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import pandas as pd


@dataclass(frozen=True)
class ImportedQuote:
    symbol: str
    name: str
    session_date: date
    close: float
    sma_200: float | None = None
    rsi_14: float | None = None
    change_pct: float | None = None
    currency: str = "USD"


def load_quotes(path: Path) -> dict[str, ImportedQuote]:
    frame = _read_table(path)
    columns = {str(column).strip().lower(): column for column in frame.columns}
    if "simbolo" not in columns or "cierre" not in columns:
        raise ValueError("La hoja tiene que incluir las columnas simbolo y cierre.")
    quotes: dict[str, ImportedQuote] = {}
    for _, row in frame.iterrows():
        symbol = str(row[columns["simbolo"]]).strip().upper()
        if not symbol or symbol == "NAN":
            continue
        close = _float_or_none(row[columns["cierre"]])
        if close is None or close <= 0:
            continue
        session = _date_or_none(row[columns["fecha_sesion"]]) if "fecha_sesion" in columns else None
        name = symbol
        if "nombre" in columns and pd.notna(row[columns["nombre"]]):
            name = str(row[columns["nombre"]]).strip() or symbol
        quotes[symbol] = ImportedQuote(
            symbol=symbol,
            name=name,
            session_date=session or date.today(),
            close=close,
            sma_200=_optional_float(row, columns, "sma_200"),
            rsi_14=_optional_float(row, columns, "rsi_14"),
        )
    if not quotes:
        raise ValueError("La hoja no contiene cierres utilizables.")
    return quotes


def situation_text(quote: ImportedQuote | None) -> str:
    if quote is None:
        return "Sin cotización"
    parts: list[str] = []
    if quote.rsi_14 is not None:
        parts.append(f"RSI 14 {quote.rsi_14:.1f}")
    if quote.sma_200 is not None:
        place = "por encima" if quote.close >= quote.sma_200 else "por debajo"
        parts.append(f"{place} de la SMA 200")
    if quote.change_pct is not None:
        parts.append(f"Hoy {quote.change_pct:+.2f}%")
    return " · ".join(parts) if parts else "Último cierre"


def _read_table(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path, encoding="utf-8-sig")
    if suffix in {".xlsx", ".xlsm"}:
        return pd.read_excel(path)
    raise ValueError("Importa un CSV o un Excel exportado por el screener.")


def _optional_float(row: pd.Series, columns: dict[str, object], name: str) -> float | None:
    if name not in columns:
        return None
    return _float_or_none(row[columns[name]])


def _float_or_none(value: object) -> float | None:
    if value is None or (isinstance(value, float) and pd.isna(value)) or pd.isna(value):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _date_or_none(value: object) -> date | None:
    if value is None or pd.isna(value):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return None
    return date.fromisoformat(text[:10])

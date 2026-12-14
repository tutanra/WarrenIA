"""Hoja de cierre en CSV y Excel."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from warrenia.domain.models import ScreenRow

COLUMNS: tuple[str, ...] = (
    "simbolo",
    "nombre",
    "mercado",
    "fecha_sesion",
    "cierre",
    "sma_20",
    "sma_50",
    "sma_200",
    "rsi_14",
    "rsi_2",
    "macd",
    "macd_senal",
    "macd_histograma",
    "atr_14",
    "rango_diario_pct",
    "volumen",
    "volumen_medio_20",
    "volumen_medio_usd_20",
    "relative_volume",
    "capitalizacion",
    "resultados_7d",
    "fecha_resultados",
    "momento_resultados",
)

NUMBER_FORMATS = {
    "cierre": "#,##0.00",
    "sma_20": "#,##0.00",
    "sma_50": "#,##0.00",
    "sma_200": "#,##0.00",
    "rsi_14": "0.00",
    "rsi_2": "0.00",
    "macd": "0.0000",
    "macd_senal": "0.0000",
    "macd_histograma": "0.0000",
    "atr_14": "0.0000",
    "rango_diario_pct": "0.00",
    "volumen": "#,##0",
    "volumen_medio_20": "#,##0",
    "volumen_medio_usd_20": "#,##0.00",
    "relative_volume": "0.00",
    "capitalizacion": "#,##0",
}

HEADER_FILL = PatternFill("solid", fgColor="1F3A32")
HEADER_FONT = Font(name="Calibri", bold=True, color="F4F1EA")
EARNINGS_FILL = PatternFill("solid", fgColor="F8F1DE")
BODY_FONT = Font(name="Calibri", color="1C1F24")


def rows_frame(rows: list[ScreenRow]) -> pd.DataFrame:
    records = [
        {
            "simbolo": row.symbol,
            "nombre": row.name,
            "mercado": row.market,
            "fecha_sesion": row.session_date.isoformat(),
            "cierre": row.close,
            "sma_20": row.sma_20,
            "sma_50": row.sma_50,
            "sma_200": row.sma_200,
            "rsi_14": row.rsi_14,
            "rsi_2": row.rsi_2,
            "macd": row.macd,
            "macd_senal": row.macd_signal,
            "macd_histograma": row.macd_histogram,
            "atr_14": row.atr_14,
            "rango_diario_pct": row.daily_range_pct,
            "volumen": row.volume,
            "volumen_medio_20": row.avg_volume_20,
            "volumen_medio_usd_20": row.avg_dollar_volume_20,
            "relative_volume": row.relative_volume,
            "capitalizacion": row.market_cap,
            "resultados_7d": "Sí" if row.earnings_within_7d else "No",
            "fecha_resultados": "" if row.earnings_date is None else row.earnings_date.isoformat(),
            "momento_resultados": row.earnings_timing,
        }
        for row in rows
    ]
    return pd.DataFrame(records, columns=list(COLUMNS))


def write_sheet(rows: list[ScreenRow], directory: Path, session: date) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    frame = rows_frame(rows)
    stem = f"warrenia_cierre_{session.isoformat()}"
    csv_path = directory / f"{stem}.csv"
    xlsx_path = directory / f"{stem}.xlsx"
    frame.to_csv(csv_path, index=False, encoding="utf-8-sig")
    frame.to_excel(xlsx_path, index=False, sheet_name="Cierre")
    _style_workbook(xlsx_path, len(frame.index))
    return csv_path, xlsx_path


def _style_workbook(path: Path, row_count: int) -> None:
    from openpyxl import load_workbook

    workbook = load_workbook(path)
    sheet = workbook["Cierre"]
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    sheet.sheet_view.showGridLines = False
    for cell in sheet[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="left", vertical="center")
    earnings_column = COLUMNS.index("resultados_7d") + 1
    for row_index in range(2, row_count + 2):
        marked = sheet.cell(row_index, earnings_column).value == "Sí"
        for column_index, name in enumerate(COLUMNS, start=1):
            cell = sheet.cell(row_index, column_index)
            cell.font = BODY_FONT
            if marked:
                cell.fill = EARNINGS_FILL
            number_format = NUMBER_FORMATS.get(name)
            if number_format:
                cell.number_format = number_format
    for column_index, name in enumerate(COLUMNS, start=1):
        width = 18 if name in {"nombre", "momento_resultados", "mercado"} else 16
        sheet.column_dimensions[get_column_letter(column_index)].width = width
    sheet.row_dimensions[1].height = 22
    workbook.save(path)

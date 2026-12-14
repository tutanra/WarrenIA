"""Componentes del Dow Jones Industrial Average."""

from __future__ import annotations

from io import StringIO

import pandas as pd
import requests

from warrenia.data.http import HEADERS

SLICKCHARTS_URL = "https://www.slickcharts.com/dowjones"
WIKIPEDIA_URL = "https://en.wikipedia.org/wiki/Dow_Jones_Industrial_Average"

# Reserva de diciembre de 2026, por si la tabla de Wikipedia cambia de forma.
FALLBACK_DJIA: tuple[tuple[str, str], ...] = (
    ("AAPL", "Apple Inc."),
    ("AMGN", "Amgen Inc."),
    ("AMZN", "Amazon.com, Inc."),
    ("AXP", "American Express Company"),
    ("BA", "Boeing Company"),
    ("CAT", "Caterpillar Inc."),
    ("CRM", "Salesforce, Inc."),
    ("CSCO", "Cisco Systems, Inc."),
    ("CVX", "Chevron Corporation"),
    ("DIS", "Walt Disney Company"),
    ("GOOGL", "Alphabet Inc."),
    ("GS", "Goldman Sachs Group, Inc."),
    ("HD", "Home Depot, Inc."),
    ("HON", "Honeywell International Inc."),
    ("IBM", "International Business Machines Corporation"),
    ("JNJ", "Johnson & Johnson"),
    ("JPM", "JPMorgan Chase & Co."),
    ("KO", "Coca-Cola Company"),
    ("MCD", "McDonald's Corporation"),
    ("MMM", "3M Company"),
    ("MRK", "Merck & Co., Inc."),
    ("MSFT", "Microsoft Corporation"),
    ("NKE", "Nike, Inc."),
    ("NVDA", "NVIDIA Corporation"),
    ("PG", "Procter & Gamble Company"),
    ("SHW", "Sherwin-Williams Company"),
    ("TRV", "Travelers Companies, Inc."),
    ("UNH", "UnitedHealth Group Incorporated"),
    ("V", "Visa Inc."),
    ("WMT", "Walmart Inc."),
)


def clean_symbol(raw: object) -> str:
    text = str(raw or "").strip().upper()
    if ":" in text:
        text = text.split(":")[-1].strip()
    text = text.split("[")[0].strip()
    text = text.replace(".", "-")
    return text


def parse_component_table(tables: list[pd.DataFrame]) -> list[tuple[str, str]]:
    candidates: list[pd.DataFrame] = []
    for table in tables:
        if isinstance(table.columns, pd.MultiIndex):
            table = table.copy()
            table.columns = [
                " ".join(
                    str(part).strip()
                    for part in column
                    if str(part).strip() and "Unnamed" not in str(part)
                ).strip()
                for column in table.columns
            ]
        columns = {str(column).strip().lower(): column for column in table.columns}
        if "symbol" not in columns:
            continue
        candidates.append(table)
    if not candidates:
        return []
    table = min(candidates, key=lambda item: abs(len(item) - 30))
    columns = {str(column).strip().lower(): column for column in table.columns}
    symbol_column = columns["symbol"]
    name_column = columns.get("company") or columns.get("name")
    components: list[tuple[str, str]] = []
    seen: set[str] = set()
    for _, row in table.iterrows():
        symbol = clean_symbol(row[symbol_column])
        if not symbol or symbol in seen or not symbol[0].isalpha():
            continue
        name = symbol if name_column is None else str(row[name_column]).strip()
        seen.add(symbol)
        components.append((symbol, name or symbol))
    return components


def _components_from(url: str) -> list[tuple[str, str]]:
    response = requests.get(url, headers={**HEADERS, "Accept": "text/html"}, timeout=30)
    response.raise_for_status()
    tables = pd.read_html(StringIO(response.text))
    components = parse_component_table(tables)
    if len(components) < 25:
        raise RuntimeError(f"la tabla del Dow devolvió {len(components)} símbolos")
    return components


def fetch_dow_components() -> tuple[list[tuple[str, str]], str]:
    for url, source in ((SLICKCHARTS_URL, "slickcharts"), (WIKIPEDIA_URL, "wikipedia")):
        try:
            return _components_from(url), source
        except (requests.RequestException, ValueError, RuntimeError):
            continue
    return list(FALLBACK_DJIA), "reserva"

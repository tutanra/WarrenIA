"""Componentes del Nasdaq-100."""

from __future__ import annotations

from io import StringIO

import pandas as pd
import requests

from warrenia.data.dow import clean_symbol
from warrenia.data.http import HEADERS

SLICKCHARTS_URL = "https://www.slickcharts.com/nasdaq100"
WIKIPEDIA_URL = "https://en.wikipedia.org/wiki/Nasdaq-100"
_EXPECTED = 101

# Reserva de diciembre de 2026, por si las tablas públicas cambian de forma.
FALLBACK_NDX: tuple[tuple[str, str], ...] = (
    ("AAPL", "Apple Inc."),
    ("MSFT", "Microsoft Corp"),
    ("NVDA", "Nvidia Corp"),
    ("AMZN", "Amazon.Com Inc"),
    ("SPCX", "Space Exploration Technologies Corp. Class A Common Stock"),
    ("META", "Meta Platforms, Inc. Class A Common Stock"),
    ("AVGO", "Broadcom Inc. Common Stock"),
    ("GOOGL", "Alphabet Inc. Class A Common Stock"),
    ("GOOG", "Alphabet Inc. Class C Capital Stock"),
    ("TSLA", "Tesla, Inc. Common Stock"),
    ("WMT", "Walmart Inc. Common Stock"),
    ("MU", "Micron Technology, Inc."),
    ("AMD", "Advanced Micro Devices"),
    ("ASML", "ASML Holding NV"),
    ("CSCO", "Cisco Systems, Inc. Common Stock (DE)"),
    ("COST", "Costco Wholesale Corp"),
    ("PLTR", "Palantir Technologies Inc. Class A Common Stock"),
    ("PANW", "Palo Alto Networks, Inc. Common Stock"),
    ("INTC", "Intel Corp"),
    ("AMGN", "Amgen Inc"),
    ("CRWD", "CrowdStrike Holdings, Inc. Class A Common Stock"),
    ("NFLX", "NetFlix Inc"),
    ("TXN", "Texas Instruments Incorporated"),
    ("AMAT", "Applied Materials Inc"),
    ("LIN", "Linde plc Ordinary Share"),
    ("LRCX", "Lam Research Corp"),
    ("SHOP", "Shopify Inc. Class A subordinate voting shares"),
    ("GILD", "Gilead Sciences Inc"),
    ("PEP", "PepsiCo, Inc."),
    ("KLAC", "KLA Corporation Common Stock"),
    ("ARM", "Arm Holdings plc American Depositary Shares"),
    ("TMUS", "T-Mobile US, Inc."),
    ("ADI", "Analog Devices, Inc."),
    ("QCOM", "Qualcomm Inc"),
    ("APP", "Applovin Corporation Class A Common Stock"),
    ("ISRG", "Intuitive Surgical Inc."),
    ("MRVL", "Marvell Technology, Inc. Common Stock"),
    ("VRTX", "Vertex Pharmaceuticals Inc"),
    ("FTNT", "Fortinet, Inc."),
    ("PDD", "PDD Holdings Inc. American Depositary Shares"),
    ("STX", "Seagate Technology Holdings PLC Ordinary Shares (Ireland)"),
    ("WDC", "Western Digital Corp."),
    ("ADP", "Automatic Data Processing"),
    ("SBUX", "Starbucks Corp"),
    ("BKNG", "Booking Holdings Inc. Common Stock"),
    ("ABNB", "Airbnb, Inc. Class A Common Stock"),
    ("REGN", "Regeneron Pharmaceuticals Inc"),
    ("MAR", "Marriott International Class A Common Stock"),
    ("SNDK", "Sandisk Corporation Common Stock"),
    ("CMCSA", "Comcast Corp"),
    ("CTAS", "Cintas Corp"),
    ("MRNA", "Moderna, Inc. Common Stock"),
    ("CSX", "CSX Corporation"),
    ("CEG", "Constellation Energy Corporation Common Stock"),
    ("SNPS", "Synopsys Inc"),
    ("MNST", "Monster Beverage Corporation"),
    ("CDNS", "Cadence Design Systems"),
    ("MDLZ", "Mondelez International, Inc. Class A"),
    ("ADBE", "Adobe Inc."),
    ("DASH", "DoorDash, Inc. Class A Common Stock"),
    ("INTU", "Intuit Inc"),
    ("MELI", "Mercado Libre, Inc"),
    ("ORLY", "O'Reilly Automotive, Inc."),
    ("HON", "Honeywell International, Inc."),
    ("DDOG", "Datadog, Inc. Class A Common Stock"),
    ("AEP", "American Electric Power Company, Inc."),
    ("MPWR", "Monolithic Power Systems, Inc."),
    ("NXPI", "NXP Semiconductors N.V."),
    ("ROST", "Ross Stores Inc"),
    ("FAST", "Fastenal Co"),
    ("LITE", "Lumentum Holdings Inc. Common Stock"),
    ("PCAR", "Paccar Inc"),
    ("IDXX", "Idexx Laboratories Inc"),
    ("HONA", "Honeywell Aerospace Inc. Common Stock"),
    ("CCEP", "Coca-Cola Europacific Partners plc Ordinary Shares"),
    ("XEL", "Xcel Energy, Inc."),
    ("KDP", "Keurig Dr Pepper Inc."),
    ("FANG", "Diamondback Energy, Inc."),
    ("ADSK", "Autodesk Inc"),
    ("EXC", "Exelon Corporation"),
    ("ROP", "Roper Technologies, Inc. Common Stock"),
    ("PYPL", "PayPal Holdings, Inc. Common Stock"),
    ("FER", "Ferrovial N.V. Ordinary Shares"),
    ("BKR", "Baker Hughes Company"),
    ("TRI", "Thomson Reuters Corporation Common Shares"),
    ("TTWO", "Take-Two Interactive Software Inc"),
    ("RKLB", "Rocket Lab Corporation Common Stock"),
    ("WDAY", "Workday, Inc. Class A Common Stock"),
    ("PAYX", "Paychex Inc"),
    ("TER", "Teradyne, Inc. Common Stock"),
    ("GEHC", "GE HealthCare Technologies Inc. Common Stock"),
    ("ALAB", "Astera Labs, Inc. Common Stock"),
    ("ODFL", "Old Dominion Freight Line"),
    ("MCHP", "Microchip Technology Inc"),
    ("AXON", "Axon Enterprise, Inc. Common Stock"),
    ("DXCM", "DexCom, Inc."),
    ("CPRT", "Copart Inc"),
    ("NBIS", "Nebius Group N.V. Class A Ordinary Shares"),
    ("CRWV", "CoreWeave, Inc. Class A Common Stock"),
    ("MSTR", "Strategy Inc Common Stock Class A"),
    ("ALNY", "Alnylam Pharmaceuticals, Inc."),
)


def parse_nasdaq100_table(tables: list[pd.DataFrame]) -> list[tuple[str, str]]:
    """Elige la tabla de componentes y devuelve símbolo y nombre."""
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
        if "symbol" not in columns and "ticker" not in columns:
            continue
        candidates.append(table)
    if not candidates:
        return []
    table = min(candidates, key=lambda item: abs(len(item) - _EXPECTED))
    columns = {str(column).strip().lower(): column for column in table.columns}
    symbol_column = columns.get("symbol") or columns["ticker"]
    name_column = columns.get("company") or columns.get("name") or columns.get("security")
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
    response = requests.get(
        url,
        headers={
            **HEADERS,
            "Accept": "text/html",
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            ),
        },
        timeout=30,
    )
    response.raise_for_status()
    tables = pd.read_html(StringIO(response.text))
    components = parse_nasdaq100_table(tables)
    if len(components) < 90:
        raise RuntimeError(f"la tabla del Nasdaq-100 devolvió {len(components)} símbolos")
    return components


def fetch_nasdaq100_components() -> tuple[list[tuple[str, str]], str]:
    for url, source in ((SLICKCHARTS_URL, "slickcharts"), (WIKIPEDIA_URL, "wikipedia")):
        try:
            return _components_from(url), source
        except (requests.RequestException, ValueError, RuntimeError):
            continue
    return list(FALLBACK_NDX), "reserva"

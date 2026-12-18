"""Un ISIN de ETC o fondo se convierte en el ticker de Yahoo que sí tiene precio."""

from __future__ import annotations

import re
from dataclasses import dataclass

import requests

from warrenia.data.http import HEADERS

_ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
_FIGI_URL = "https://api.openfigi.com/v3/mapping"
_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"

# Bolsas con histórico en Yahoo. El resto de códigos de OpenFIGI son venues de reporte.
_YAHOO_SUFFIX = {
    "US": "",
    "UA": "",
    "UN": "",
    "UW": "",
    "UQ": "",
    "LN": ".L",
    "GY": ".DE",
    "GR": ".F",
    "FP": ".PA",
    "IM": ".MI",
    "NA": ".AS",
    "SW": ".SW",
    "BB": ".BR",
    "SM": ".MC",
    "ID": ".IR",
    "AV": ".VI",
    "SS": ".ST",
    "DC": ".CO",
    "NO": ".OL",
    "FH": ".HE",
    "PL": ".LS",
    "PW": ".WA",
}
_EXCHANGE_RANK = {"LN": 0, "GY": 1, "FP": 2, "IM": 3, "NA": 4, "SW": 5, "US": 6}
_MINOR_UNITS = {"GBp", "GBX", "ZAc", "ILA"}


@dataclass(frozen=True)
class Listing:
    symbol: str
    name: str
    currency: str
    exchange: str


def is_isin(token: str) -> bool:
    return _ISIN.fullmatch(token.strip().upper()) is not None


def choose_listing(options: list[Listing], currency: str = "USD") -> Listing | None:
    """Dentro de la divisa pedida, la bolsa más líquida. Los peniques no cuentan."""
    wanted = currency.upper()
    usable = [item for item in options if item.currency and item.currency not in _MINOR_UNITS]
    matched = [item for item in usable if item.currency.upper() == wanted]
    if not matched:
        return None
    return min(matched, key=lambda item: _EXCHANGE_RANK.get(item.exchange, 50))


def resolve_order_symbol(token: str, currency: str = "USD") -> Listing | None:
    """Un ticker se queda en su divisa. Un ISIN pasa a la cotización de la divisa pedida."""
    symbol = token.strip().upper()
    wanted = currency.upper()
    if not is_isin(symbol):
        actual = trading_currency(symbol)
        if actual is None:
            if "." not in symbol and wanted == "USD":
                return Listing(symbol=symbol, name="", currency="USD", exchange="")
            return None
        if actual.upper() != wanted:
            return None
        return Listing(symbol=symbol, name="", currency=actual, exchange="")
    try:
        payload = requests.post(
            _FIGI_URL,
            json=[{"idType": "ID_ISIN", "idValue": symbol}],
            headers={**HEADERS, "Content-Type": "application/json"},
            timeout=30,
        )
        payload.raise_for_status()
        body = payload.json()
    except (requests.RequestException, ValueError):
        return None
    candidates = listings_from_figi(body if isinstance(body, list) else [])
    priced = [item for item in (_priced(candidate) for candidate in candidates[:8]) if item is not None]
    return choose_listing(priced, wanted)


def trading_currency(symbol: str) -> str | None:
    listing = _priced(Listing(symbol=symbol, name="", currency="", exchange=""))
    if listing is None or listing.currency in _MINOR_UNITS:
        return None
    return listing.currency


def listings_from_figi(payload: list) -> list[Listing]:
    if not payload or not isinstance(payload[0], dict):
        return []
    rows = payload[0].get("data") or []
    found: list[Listing] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        exchange = str(row.get("exchCode") or "")
        ticker = str(row.get("ticker") or "").strip().upper()
        if exchange not in _YAHOO_SUFFIX or not ticker:
            continue
        symbol = f"{ticker}{_YAHOO_SUFFIX[exchange]}"
        if symbol in seen:
            continue
        seen.add(symbol)
        found.append(
            Listing(
                symbol=symbol,
                name=readable_name(str(row.get("name") or ticker)),
                currency="",
                exchange=exchange,
            )
        )
    found.sort(key=lambda item: _EXCHANGE_RANK.get(item.exchange, 50))
    return found


def readable_name(raw: str) -> str:
    words = []
    for word in raw.split():
        if word.upper() in {"ETC", "ETF", "ETP", "UCITS", "PLC"}:
            words.append(word.upper())
        else:
            words.append(word.capitalize())
    return " ".join(words).replace("Ishares", "iShares")


def _priced(candidate: Listing) -> Listing | None:
    try:
        response = requests.get(
            _CHART_URL.format(symbol=candidate.symbol),
            params={"interval": "1d", "range": "5d"},
            headers=HEADERS,
            timeout=20,
        )
        response.raise_for_status()
        results = (response.json().get("chart") or {}).get("result") or []
    except (requests.RequestException, ValueError):
        return None
    if not results or not isinstance(results[0], dict):
        return None
    meta = results[0].get("meta") or {}
    currency = str(meta.get("currency") or "")
    price = meta.get("regularMarketPrice")
    if not currency or not isinstance(price, (int, float)) or price <= 0:
        return None
    return Listing(
        symbol=candidate.symbol,
        name=candidate.name,
        currency=currency,
        exchange=candidate.exchange,
    )

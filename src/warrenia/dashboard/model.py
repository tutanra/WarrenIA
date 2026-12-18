"""Cotizaciones del panel y montaje de Dow Jones y Nasdaq."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from statistics import median

from warrenia.data.nasdaq import parse_market_cap


@dataclass(frozen=True)
class MarketQuote:
    symbol: str
    name: str
    price: float
    change_pct: float
    market_cap: float
    markets: frozenset[str]
    currency: str = "USD"

    def with_market(self, market: str) -> MarketQuote:
        return MarketQuote(
            symbol=self.symbol,
            name=self.name,
            price=self.price,
            change_pct=self.change_pct,
            market_cap=self.market_cap,
            markets=self.markets | frozenset({market}),
            currency=self.currency,
        )

    def with_live(self, live: MarketQuote) -> MarketQuote:
        """Precio y variación de la cotización en vivo, conservando el mercado y la capitalización."""
        name = self.name if self.name.strip() and self.name.upper() != self.symbol else live.name
        return MarketQuote(
            symbol=self.symbol,
            name=name,
            price=live.price,
            change_pct=live.change_pct,
            market_cap=self.market_cap or live.market_cap,
            markets=self.markets | live.markets,
            currency=live.currency or self.currency,
        )


@dataclass(frozen=True)
class IndexLevel:
    price: float
    change_pct: float


@dataclass(frozen=True)
class MarketBook:
    updated_at: datetime
    quotes: dict[str, MarketQuote]
    indexes: dict[str, IndexLevel] = field(default_factory=dict)


def index_from_yahoo(payload: dict) -> IndexLevel | None:
    """Nivel y variación del índice en la respuesta del gráfico de Yahoo."""
    results = (payload.get("chart") or {}).get("result") or []
    if not results or not isinstance(results[0], dict):
        return None
    meta = results[0].get("meta") or {}
    price = parse_price(meta.get("regularMarketPrice"))
    change = parse_percent(meta.get("regularMarketChangePercent"))
    if price is None or change is None:
        return None
    return IndexLevel(price=price, change_pct=change)


def parse_price(raw: object) -> float | None:
    text = str(raw or "").strip().replace("$", "").replace(",", "").replace(" ", "")
    if text.upper() in {"", "N/A", "NA", "NONE", "—", "-", "UNCH"}:
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    if value <= 0:
        return None
    return value


def parse_percent(raw: object) -> float | None:
    text = str(raw or "").strip().replace("%", "").replace(",", "").replace(" ", "")
    if text.upper() in {"", "N/A", "NA", "NONE", "—", "-", "UNCH"}:
        return None
    if text.startswith("+"):
        text = text[1:]
    try:
        return float(text)
    except ValueError:
        return None


def clean_company_name(name: str, symbol: str) -> str:
    text = " ".join(name.split())
    markers = (
        " Common Stock",
        " Common Shares",
        " Common Units",
        " Ordinary Shares",
        " Class A ",
        " Class B ",
        " Class C ",
        " American Depositary",
        " Depositary Shares",
    )
    cut = len(text)
    for marker in markers:
        index = text.find(marker)
        if 0 < index < cut:
            cut = index
    text = text[:cut].strip(" -,")
    return text or symbol


def parse_screener_row(row: dict) -> MarketQuote | None:
    symbol = str(row.get("symbol") or "").strip().upper()
    if not symbol or not symbol[0].isalpha():
        return None
    price = parse_price(row.get("lastsale"))
    if price is None:
        return None
    change = parse_percent(row.get("pctchange"))
    cap = parse_market_cap(row.get("marketCap")) or 0.0
    name = clean_company_name(str(row.get("name") or symbol), symbol)
    return MarketQuote(
        symbol=symbol,
        name=name,
        price=price,
        change_pct=0.0 if change is None else change,
        market_cap=cap,
        markets=frozenset({"nasdaq"}),
    )


def assemble_book(
    rows: list[dict],
    dow_components: list[tuple[str, str]],
    supplements: dict[str, MarketQuote],
    updated_at: datetime,
    nasdaq100: list[tuple[str, str]] | None = None,
) -> MarketBook:
    """El listado Nasdaq alimenta los precios. Dow y Nasdaq 100 marcan quién entra en cada mapa."""
    quotes: dict[str, MarketQuote] = {}
    for row in rows:
        quote = parse_screener_row(row)
        if quote is None:
            continue
        quotes[quote.symbol] = quote
    _mark(quotes, supplements, dow_components, "dow")
    _mark(quotes, supplements, nasdaq100 or [], "nasdaq100")
    for symbol, extra in supplements.items():
        current = quotes.get(symbol)
        if current is None:
            quotes[symbol] = extra
            continue
        quotes[symbol] = current.with_live(extra)
    return MarketBook(updated_at=updated_at, quotes=quotes)


def _mark(
    quotes: dict[str, MarketQuote],
    supplements: dict[str, MarketQuote],
    components: list[tuple[str, str]],
    market: str,
) -> None:
    for symbol, _name in components:
        current = quotes.get(symbol)
        if current is not None:
            quotes[symbol] = current.with_market(market)
            continue
        extra = supplements.get(symbol)
        if extra is not None:
            quotes[symbol] = extra.with_market(market)


CHART_LIMIT = 200


def largest_quotes(quotes: list[MarketQuote], limit: int = CHART_LIMIT) -> list[MarketQuote]:
    """Las de mayor capitalización, que son las que entran en el mapa."""
    ranked = [quote for quote in quotes if quote.market_cap > 0]
    ranked.sort(key=lambda quote: quote.market_cap, reverse=True)
    return ranked[:limit]


def cap_weighted_change(quotes: list[MarketQuote]) -> float | None:
    capital = sum(quote.market_cap for quote in quotes if quote.market_cap > 0)
    if capital <= 0:
        return None
    weighted = sum(quote.change_pct * quote.market_cap for quote in quotes if quote.market_cap > 0)
    return weighted / capital


@dataclass(frozen=True)
class MarketPulse:
    rising: int
    falling: int
    flat: int
    rising_pct: int
    falling_pct: int
    flat_pct: int
    cap_rising_pct: float | None
    median_change: float | None
    leader: MarketQuote | None
    laggard: MarketQuote | None


def market_pulse(quotes: list[MarketQuote]) -> MarketPulse:
    """Cuántos valores suben o bajan, y cómo se reparte la capitalización."""
    usable = [quote for quote in quotes if quote.price > 0]
    rising = sum(1 for quote in usable if quote.change_pct > 0)
    falling = sum(1 for quote in usable if quote.change_pct < 0)
    flat = len(usable) - rising - falling
    rising_pct, falling_pct, flat_pct = _percent_shares([rising, falling, flat])
    capital = sum(quote.market_cap for quote in usable if quote.market_cap > 0)
    cap_up = sum(quote.market_cap for quote in usable if quote.market_cap > 0 and quote.change_pct > 0)
    changes = [quote.change_pct for quote in usable]
    leader = max(usable, key=lambda quote: quote.change_pct) if usable else None
    laggard = min(usable, key=lambda quote: quote.change_pct) if usable else None
    return MarketPulse(
        rising=rising,
        falling=falling,
        flat=flat,
        rising_pct=rising_pct,
        falling_pct=falling_pct,
        flat_pct=flat_pct,
        cap_rising_pct=None if capital <= 0 else cap_up / capital * 100,
        median_change=None if not changes else median(changes),
        leader=leader,
        laggard=laggard,
    )


def _percent_shares(counts: list[int]) -> list[int]:
    total = sum(counts)
    if total <= 0:
        return [0 for _ in counts]
    raw = [count * 100 / total for count in counts]
    floors = [int(value) for value in raw]
    leftover = 100 - sum(floors)
    order = sorted(range(len(counts)), key=lambda index: (raw[index] - floors[index], counts[index]), reverse=True)
    for index in order[:leftover]:
        floors[index] += 1
    return floors

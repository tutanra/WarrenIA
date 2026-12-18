"""Cartera simulada: la compra queda fija al precio de esa hora y el estado usa el precio actual."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from warrenia.domain.calendar import NY, SESSION_CLOSE, as_ny
from warrenia.simulation.sheet import ImportedQuote, situation_text
from warrenia.simulation.when import order_clock


@dataclass
class Position:
    symbol: str
    name: str
    contribution: float
    shares: float
    buy_price: float
    buy_session: date
    buy_at: datetime
    currency: str = "USD"

    @property
    def cost(self) -> float:
        return self.contribution


@dataclass(frozen=True)
class Valuation:
    symbol: str
    name: str
    contribution: float
    shares: float
    buy_price: float
    buy_session: date
    buy_at: datetime
    current_price: float | None
    current_session: date | None
    market_value: float | None
    result: float | None
    result_pct: float | None
    situation: str
    currency: str = "USD"


class Portfolio:
    def __init__(self, positions: dict[str, Position] | None = None) -> None:
        self.positions = dict(positions or {})

    def buy(
        self,
        orders: list[tuple[str, float]],
        quotes: dict[str, ImportedQuote],
        bought_at: datetime | None = None,
        shares_for: dict[str, float] | None = None,
    ) -> list[str]:
        notes: list[str] = []
        for symbol, amount in orders:
            quote = quotes.get(symbol)
            if quote is None:
                notes.append(f"{symbol} no tiene último cierre descargable.")
                continue
            stated = None if shares_for is None else shares_for.get(symbol)
            bought = amount / quote.close if stated is None else stated
            current = self.positions.get(symbol)
            name = company_name(symbol, current.name if current else "", quote)
            when = _aware(bought_at) or _close_of(quote.session_date)
            clock = "" if bought_at is None else f" Orden: {order_clock(when)}."
            unit = quote.currency or "USD"
            if current is not None and current.currency != unit:
                notes.append(f"{symbol} ya está en {current.currency}.")
                continue
            if current is None:
                self.positions[symbol] = Position(
                    symbol=symbol,
                    name=name,
                    contribution=amount,
                    shares=bought,
                    buy_price=quote.close,
                    buy_session=quote.session_date,
                    buy_at=when,
                    currency=unit,
                )
                notes.append(f"{symbol} comprado a {quote.close:.2f} {unit}.{clock}")
                continue
            contribution = current.contribution + amount
            shares = current.shares + bought
            self.positions[symbol] = Position(
                symbol=symbol,
                name=name,
                contribution=contribution,
                shares=shares,
                buy_price=contribution / shares,
                buy_session=current.buy_session,
                buy_at=current.buy_at,
                currency=current.currency,
            )
            notes.append(f"{symbol}: se añade aportación. Precio medio {contribution / shares:.2f} {unit}.{clock}")
        return notes

    def revise(self, symbol: str, shares: float, buy_price: float, buy_at: datetime) -> None:
        """Sustituye títulos, precio y momento de una compra ya hecha."""
        current = self.positions.get(symbol)
        if current is None:
            raise KeyError(symbol)
        if shares <= 0 or buy_price <= 0:
            raise ValueError("Los títulos y el precio tienen que ser mayores que cero.")
        when = _aware(buy_at)
        if when is None:
            raise ValueError("Indica el día y la hora.")
        self.positions[symbol] = Position(
            symbol=current.symbol,
            name=current.name,
            contribution=shares * buy_price,
            shares=shares,
            buy_price=buy_price,
            buy_session=as_ny(when).date(),
            buy_at=when,
            currency=current.currency,
        )

    def remove(self, symbol: str) -> bool:
        return self.positions.pop(symbol, None) is not None

    def valuate(self, quotes: dict[str, ImportedQuote]) -> list[Valuation]:
        rows: list[Valuation] = []
        for position in sorted(self.positions.values(), key=lambda item: item.symbol):
            quote = quotes.get(position.symbol)
            if quote is not None and not _same_currency(position.currency, quote.currency):
                quote = None
            if quote is None:
                rows.append(_valuation(position, situation="Sin cotización"))
                continue
            market_value = round(position.shares * quote.close, 2)
            result = round(market_value - position.contribution, 2)
            result_pct = round(result / position.contribution * 100, 2) if position.contribution else None
            rows.append(
                _valuation(
                    position,
                    current_price=quote.close,
                    current_session=quote.session_date,
                    market_value=market_value,
                    result=result,
                    result_pct=result_pct,
                    situation=situation_text(quote),
                    name=company_name(position.symbol, position.name, quote),
                )
            )
        return rows

    def adopt_names(self, quotes: dict[str, ImportedQuote]) -> bool:
        """Sustituye el ticker por el nombre de la empresa cuando la cotización lo trae."""
        changed = False
        for position in self.positions.values():
            name = company_name(position.symbol, position.name, quotes.get(position.symbol))
            if name != position.name:
                position.name = name
                changed = True
        return changed


def _close_of(session: date) -> datetime:
    return datetime.combine(session, SESSION_CLOSE, tzinfo=NY)


def _aware(moment: datetime | None) -> datetime | None:
    if moment is None:
        return None
    if moment.tzinfo is None:
        return moment.replace(tzinfo=NY)
    return moment


def _stored_clock(item: dict) -> datetime:
    raw = item.get("buy_at")
    if raw:
        parsed = datetime.fromisoformat(str(raw))
        return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=NY)
    return _close_of(date.fromisoformat(item["buy_session"]))


def _same_currency(held: str, quoted: str) -> bool:
    return (held or "USD").upper() == (quoted or held or "USD").upper()


def _valuation(position: Position, **changes: object) -> Valuation:
    data = {
        "symbol": position.symbol,
        "name": position.name,
        "contribution": position.contribution,
        "shares": position.shares,
        "buy_price": position.buy_price,
        "buy_session": position.buy_session,
        "buy_at": position.buy_at,
        "current_price": None,
        "current_session": None,
        "market_value": None,
        "result": None,
        "result_pct": None,
        "situation": "Sin cotización",
        "currency": position.currency or "USD",
    }
    data.update(changes)
    return Valuation(**data)  # type: ignore[arg-type]


def _position_from_item(item: dict) -> tuple[Position, bool]:
    symbol = str(item["symbol"]).upper()
    name = str(item.get("name") or symbol)
    stored = str(item.get("currency") or "").strip().upper()
    currency = stored or "USD"
    changed = False
    if not stored and symbol == "IGLN.L" and "GOLD" in name.upper():
        symbol = "EGLN.L"
        currency = "EUR"
        changed = True
    position = Position(
        symbol=symbol,
        name=name,
        contribution=float(item["contribution"]),
        shares=float(item["shares"]),
        buy_price=float(item["buy_price"]),
        buy_session=date.fromisoformat(item["buy_session"]),
        buy_at=_stored_clock(item),
        currency=currency,
    )
    return position, changed


_RESULT_ORDER = {"USD": 0, "EUR": 1, "GBP": 2}


def summarize_results(rows: list[Valuation]) -> tuple[str, float | None]:
    """Resultado por divisa. El número solo sirve de color cuando hay una."""
    groups: dict[str, list[Valuation]] = {}
    for row in rows:
        if row.result is None:
            continue
        groups.setdefault(row.currency or "USD", []).append(row)
    if not groups:
        return "", None
    parts: list[str] = []
    totals: list[float] = []
    for currency in sorted(groups, key=lambda item: (_RESULT_ORDER.get(item, 50), item)):
        items = groups[currency]
        total = sum(item.result or 0 for item in items)
        contribution = sum(item.contribution for item in items)
        percent = total / contribution * 100 if contribution else 0
        parts.append(f"{total:+,.2f} {currency} · {percent:+.2f}%")
        totals.append(total)
    tone = totals[0] if len(totals) == 1 else None
    return "Resultado " + "  ·  ".join(parts), tone


def company_name(symbol: str, stored: str, quote: ImportedQuote | None) -> str:
    for candidate in ((quote.name if quote else ""), stored):
        text = candidate.strip()
        if text and text.upper() != symbol.upper():
            return text
    return symbol


def save_portfolio(portfolio: Portfolio, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "positions": [
            {
                "symbol": position.symbol,
                "name": position.name,
                "contribution": position.contribution,
                "shares": position.shares,
                "buy_price": position.buy_price,
                "buy_session": position.buy_session.isoformat(),
                "buy_at": position.buy_at.isoformat(),
                "currency": position.currency,
            }
            for position in portfolio.positions.values()
        ]
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load_portfolio(path: Path) -> Portfolio:
    if not path.exists():
        return Portfolio()
    payload = json.loads(path.read_text(encoding="utf-8"))
    positions: dict[str, Position] = {}
    migrated = False
    for item in payload.get("positions", []):
        position, changed = _position_from_item(item)
        migrated = migrated or changed
        positions[position.symbol] = position
    portfolio = Portfolio(positions)
    if migrated and path.exists():
        save_portfolio(portfolio, path)
    return portfolio

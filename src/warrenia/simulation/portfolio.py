"""Cartera simulada: la compra queda fija al precio de esa hora y el estado usa el precio actual."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from warrenia.domain.calendar import NY, SESSION_CLOSE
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


class Portfolio:
    def __init__(self, positions: dict[str, Position] | None = None) -> None:
        self.positions = dict(positions or {})

    def buy(
        self,
        orders: list[tuple[str, float]],
        quotes: dict[str, ImportedQuote],
        bought_at: datetime | None = None,
    ) -> list[str]:
        notes: list[str] = []
        for symbol, amount in orders:
            quote = quotes.get(symbol)
            if quote is None:
                notes.append(f"{symbol} no tiene último cierre descargable.")
                continue
            bought = amount / quote.close
            current = self.positions.get(symbol)
            name = company_name(symbol, current.name if current else "", quote)
            when = _aware(bought_at) or _close_of(quote.session_date)
            clock = "" if bought_at is None else f" Orden: {order_clock(when)}."
            if current is None:
                self.positions[symbol] = Position(
                    symbol=symbol,
                    name=name,
                    contribution=amount,
                    shares=bought,
                    buy_price=quote.close,
                    buy_session=quote.session_date,
                    buy_at=when,
                )
                notes.append(f"{symbol} comprado a {quote.close:.2f} USD.{clock}")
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
            )
            notes.append(f"{symbol}: se añade aportación. Precio medio {contribution / shares:.2f} USD.{clock}")
        return notes

    def valuate(self, quotes: dict[str, ImportedQuote]) -> list[Valuation]:
        rows: list[Valuation] = []
        for position in sorted(self.positions.values(), key=lambda item: item.symbol):
            quote = quotes.get(position.symbol)
            if quote is None:
                rows.append(
                    Valuation(
                        symbol=position.symbol,
                        name=position.name,
                        contribution=position.contribution,
                        shares=position.shares,
                        buy_price=position.buy_price,
                        buy_session=position.buy_session,
                        buy_at=position.buy_at,
                        current_price=None,
                        current_session=None,
                        market_value=None,
                        result=None,
                        result_pct=None,
                        situation="Sin cotización",
                    )
                )
                continue
            market_value = round(position.shares * quote.close, 2)
            result = round(market_value - position.contribution, 2)
            result_pct = round(result / position.contribution * 100, 2) if position.contribution else None
            rows.append(
                Valuation(
                    symbol=position.symbol,
                    name=company_name(position.symbol, position.name, quote),
                    contribution=position.contribution,
                    shares=position.shares,
                    buy_price=position.buy_price,
                    buy_session=position.buy_session,
                    buy_at=position.buy_at,
                    current_price=quote.close,
                    current_session=quote.session_date,
                    market_value=market_value,
                    result=result,
                    result_pct=result_pct,
                    situation=situation_text(quote),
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
    for item in payload.get("positions", []):
        position = Position(
            symbol=str(item["symbol"]).upper(),
            name=str(item.get("name") or item["symbol"]),
            contribution=float(item["contribution"]),
            shares=float(item["shares"]),
            buy_price=float(item["buy_price"]),
            buy_session=date.fromisoformat(item["buy_session"]),
            buy_at=_stored_clock(item),
        )
        positions[position.symbol] = position
    return Portfolio(positions)

"""Interpretación de tickers y de su aportación."""

from __future__ import annotations


def parse_one_symbol(text: str) -> str:
    """Un solo ticker o ISIN, sin importe al lado."""
    chunks = [part.strip() for part in text.replace(";", ",").split(",") if part.strip()]
    if len(chunks) != 1 or any(separator in chunks[0] for separator in (":", "=", " ")):
        raise ValueError("Con importe de la compra indica un solo ticker o ISIN.")
    return _clean_symbol(chunks[0])


def parse_orders(text: str, default_amount: float) -> list[tuple[str, float]]:
    chunks = [part.strip() for part in text.replace(";", ",").split(",") if part.strip()]
    if not chunks:
        raise ValueError("Escribe un ticker, o varios separados por comas.")
    orders: list[tuple[str, float]] = []
    seen: set[str] = set()
    for chunk in chunks:
        symbol, amount = _split_chunk(chunk, default_amount)
        if symbol in seen:
            raise ValueError(f"{symbol} está repetido.")
        if amount <= 0:
            raise ValueError(f"La aportación de {symbol} tiene que ser mayor que cero.")
        seen.add(symbol)
        orders.append((symbol, amount))
    return orders


def _split_chunk(chunk: str, default_amount: float) -> tuple[str, float]:
    for separator in (":", "="):
        if separator in chunk:
            symbol, amount_text = chunk.split(separator, 1)
            return _clean_symbol(symbol), _parse_amount(amount_text)
    parts = chunk.split()
    if len(parts) == 2:
        return _clean_symbol(parts[0]), _parse_amount(parts[1])
    if len(parts) == 1:
        if default_amount <= 0:
            raise ValueError(f"Indica la aportación de {parts[0].upper()}.")
        return _clean_symbol(parts[0]), float(default_amount)
    raise ValueError(f"No se entiende «{chunk}». Usa AAPL o AAPL:1500.")


def _clean_symbol(raw: str) -> str:
    symbol = raw.strip().upper()
    if not symbol or not symbol[0].isalpha():
        raise ValueError(f"«{raw}» no es un ticker ni un ISIN.")
    return symbol


def _parse_amount(raw: str) -> float:
    text = raw.strip().replace(" ", "").replace(",", "")
    try:
        return float(text)
    except ValueError as exc:
        raise ValueError(f"«{raw}» no es un importe.") from exc

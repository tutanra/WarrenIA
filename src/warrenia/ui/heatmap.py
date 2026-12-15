"""Mapa de temperatura de un índice."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QToolTip, QWidget

from warrenia.dashboard.heat import heat_rgb
from warrenia.dashboard.model import MarketQuote
from warrenia.dashboard.treemap import TileRect, treemap
from warrenia.ui.theme import current_palette, px, ui_scale


class HeatMap(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._quotes: list[MarketQuote] = []
        self._hits: list[tuple[TileRect, MarketQuote]] = []
        self._canvas = current_palette().window
        self.setMouseTracking(True)
        self.apply_scale()

    def apply_scale(self) -> None:
        self.setMinimumHeight(px(220))
        self.update()

    def set_quotes(self, quotes: list[MarketQuote]) -> None:
        self._quotes = [quote for quote in quotes if quote.market_cap > 0 and quote.price > 0]
        self._quotes.sort(key=lambda quote: -quote.market_cap)
        self._hits = []
        self.update()

    def set_canvas(self, color: str) -> None:
        self._canvas = color
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(self._canvas))
        if not self._quotes or self.width() < 4 or self.height() < 4:
            painter.setPen(QColor(current_palette().muted))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Sin valores")
            self._hits = []
            painter.end()
            return
        rects = treemap([quote.market_cap for quote in self._quotes], float(self.width()), float(self.height()))
        hits: list[tuple[TileRect, MarketQuote]] = []
        for quote, tile in zip(self._quotes, rects):
            inset = TileRect(tile.x + 1, tile.y + 1, tile.width - 2, tile.height - 2)
            if inset.width < 1 or inset.height < 1:
                continue
            red, green, blue = heat_rgb(quote.change_pct)
            painter.fillRect(int(inset.x), int(inset.y), int(inset.width), int(inset.height), QColor(red, green, blue))
            _draw_label(painter, inset, quote)
            hits.append((inset, quote))
        self._hits = hits
        painter.end()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        point = event.position()
        for tile, quote in self._hits:
            if tile.x <= point.x() <= tile.x + tile.width and tile.y <= point.y() <= tile.y + tile.height:
                QToolTip.showText(event.globalPosition().toPoint(), _tip(quote), self)
                return
        QToolTip.hideText()


def _draw_label(painter: QPainter, tile: TileRect, quote: MarketQuote) -> None:
    if tile.width < 36 or tile.height < 18:
        return
    base = 8 if tile.height < 36 else 11 if tile.height < 64 else 13
    size = max(1, round(base * ui_scale()))
    font = QFont("Segoe UI", size)
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(QPen(QColor("#F4F7F4")))
    symbol_rect_height = px(16 if base < 11 else 20)
    painter.drawText(
        int(tile.x) + 4,
        int(tile.y) + 2,
        int(tile.width) - 8,
        symbol_rect_height,
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
        quote.symbol,
    )
    if tile.height < 40 or tile.width < 52:
        return
    font.setBold(False)
    font.setPointSize(max(px(8), size - 2))
    painter.setFont(font)
    painter.drawText(
        int(tile.x) + 4,
        int(tile.y) + symbol_rect_height,
        int(tile.width) - 8,
        px(16),
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
        f"{quote.change_pct:+.2f}%",
    )


def _tip(quote: MarketQuote) -> str:
    return (
        f"{quote.symbol} · {quote.name}\n"
        f"{quote.price:,.2f} USD\n"
        f"{quote.change_pct:+.2f}%\n"
        f"Capitalización {_cap(quote.market_cap)}"
    )


def _cap(value: float) -> str:
    if value >= 1_000_000_000_000:
        return f"{value / 1_000_000_000_000:,.2f} billones USD"
    if value >= 1_000_000_000:
        return f"{value / 1_000_000_000:,.2f} mil millones USD"
    if value >= 1_000_000:
        return f"{value / 1_000_000:,.1f} millones USD"
    return f"{value:,.0f} USD"

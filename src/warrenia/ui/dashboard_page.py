"""Página del panel: Dow Jones y Nasdaq en mapas separados."""

from __future__ import annotations

from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSplitter, QVBoxLayout, QWidget
from PyQt6.QtCore import Qt

from warrenia.dashboard.model import (
    CHART_LIMIT,
    MarketBook,
    MarketPulse,
    cap_weighted_change,
    largest_quotes,
    market_pulse,
)
from warrenia.domain.calendar import as_ny
from warrenia.ui.heatmap import HeatMap


class DashboardPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("page")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        self.hint = QLabel(
            "Cada cuadro es un valor del índice. El tamaño es la capitalización y el color, "
            "la variación del día: verde si gana y rojo si pierde. "
            f"El mapa muestra las {CHART_LIMIT} de mayor capitalización."
        )
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.dow_title, self.dow_change, self.dow_bar, self.dow_breadth, self.dow_detail, self.dow_map, dow_card = (
            _market_card("Dow Jones")
        )
        (
            self.nasdaq_title,
            self.nasdaq_change,
            self.nasdaq_bar,
            self.nasdaq_breadth,
            self.nasdaq_detail,
            self.nasdaq_map,
            nasdaq_card,
        ) = _market_card("Nasdaq")
        splitter.addWidget(dow_card)
        splitter.addWidget(nasdaq_card)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter, 1)
        self.status = QLabel("Sin cotizaciones guardadas.")
        self.status.setObjectName("muted")
        layout.addWidget(self.status)

    def set_status(self, text: str) -> None:
        self.status.setText(text)

    def set_book(self, book: MarketBook | None) -> None:
        if book is None or not book.quotes:
            self.dow_map.set_quotes([])
            self.nasdaq_map.set_quotes([])
            _paint_change(self.dow_change, None)
            _paint_change(self.nasdaq_change, None)
            _paint_pulse(self.dow_bar, self.dow_breadth, self.dow_detail, market_pulse([]))
            _paint_pulse(self.nasdaq_bar, self.nasdaq_breadth, self.nasdaq_detail, market_pulse([]))
            self.status.setText("Sin cotizaciones guardadas.")
            return
        dow = [quote for quote in book.quotes.values() if "dow" in quote.markets]
        nasdaq = [quote for quote in book.quotes.values() if "nasdaq" in quote.markets]
        shown_dow = largest_quotes(dow)
        shown_nasdaq = largest_quotes(nasdaq)
        self.dow_map.set_quotes(shown_dow)
        self.nasdaq_map.set_quotes(shown_nasdaq)
        _paint_change(self.dow_change, cap_weighted_change(shown_dow))
        _paint_change(self.nasdaq_change, cap_weighted_change(shown_nasdaq))
        _paint_pulse(self.dow_bar, self.dow_breadth, self.dow_detail, market_pulse(shown_dow))
        _paint_pulse(self.nasdaq_bar, self.nasdaq_breadth, self.nasdaq_detail, market_pulse(shown_nasdaq))
        stamp = as_ny(book.updated_at).strftime("%H:%M")
        self.status.setText(
            f"Actualizado a las {stamp} (hora de Nueva York). "
            f"Dow Jones {_shown(len(shown_dow), len(dow))}, "
            f"Nasdaq {_shown(len(shown_nasdaq), len(nasdaq))}. "
            "Se renueva cada 5 minutos."
        )


def _shown(visible: int, total: int) -> str:
    if visible < total:
        return f"{visible} de {total} valores"
    return f"{total} valores"


def _market_card(title: str) -> tuple[QLabel, QLabel, "_BreadthBar", QLabel, QLabel, HeatMap, QFrame]:
    card = QFrame()
    card.setObjectName("tableCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(12, 10, 12, 12)
    layout.setSpacing(6)
    header = QHBoxLayout()
    name = QLabel(title)
    name.setObjectName("phaseTitle")
    change = QLabel("—")
    header.addWidget(name)
    header.addStretch(1)
    header.addWidget(change)
    bar = _BreadthBar()
    breadth = QLabel("—")
    breadth.setWordWrap(True)
    breadth.setTextFormat(Qt.TextFormat.RichText)
    detail = QLabel("")
    detail.setObjectName("muted")
    detail.setWordWrap(True)
    heat = HeatMap()
    layout.addLayout(header)
    layout.addWidget(bar)
    layout.addWidget(breadth)
    layout.addWidget(detail)
    layout.addWidget(heat, 1)
    return name, change, bar, breadth, detail, heat, card


class _BreadthBar(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(8)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(2)
        self.up = _swatch("#249660")
        self.flat = _swatch("#3A414B")
        self.down = _swatch("#B04E44")
        self._layout.addWidget(self.up)
        self._layout.addWidget(self.flat)
        self._layout.addWidget(self.down)

    def set_counts(self, rising: int, flat: int, falling: int) -> None:
        for widget, count in ((self.up, rising), (self.flat, flat), (self.down, falling)):
            widget.setVisible(count > 0)
            self._layout.setStretchFactor(widget, count)


def _swatch(color: str) -> QFrame:
    frame = QFrame()
    frame.setStyleSheet(f"background: {color}; border-radius: 3px;")
    return frame


def _paint_pulse(bar: _BreadthBar, breadth: QLabel, detail: QLabel, pulse: MarketPulse) -> None:
    bar.set_counts(pulse.rising, pulse.flat, pulse.falling)
    if pulse.rising + pulse.falling + pulse.flat == 0:
        breadth.setText("—")
        detail.setText("")
        return
    parts = [f'<span style="color:#8FCBB3">{pulse.rising_pct}% en verde</span>']
    if pulse.flat_pct:
        parts.append(f'<span style="color:#A7A29A">{pulse.flat_pct}% sin cambio</span>')
    parts.append(f'<span style="color:#E0A090">{pulse.falling_pct}% en rojo</span>')
    breadth.setText(" · ".join(parts))
    lines: list[str] = []
    if pulse.cap_rising_pct is not None and pulse.median_change is not None:
        lines.append(
            f"{pulse.cap_rising_pct:.0f}% de la capitalización sube · mediana {pulse.median_change:+.2f}%"
        )
    if pulse.leader is not None and pulse.laggard is not None and pulse.leader.symbol != pulse.laggard.symbol:
        lines.append(
            f"Mayor alza {pulse.leader.symbol} {pulse.leader.change_pct:+.2f}%"
            f" · mayor caída {pulse.laggard.symbol} {pulse.laggard.change_pct:+.2f}%"
        )
    detail.setText("\n".join(lines))


def _paint_change(label: QLabel, change: float | None) -> None:
    if change is None:
        label.setText("—")
        label.setStyleSheet("color: #A7A29A; background: transparent; font-weight: 600;")
        return
    if change > 0.05:
        color = "#8FCBB3"
    elif change < -0.05:
        color = "#E0A090"
    else:
        color = "#A7A29A"
    label.setText(f"{change:+.2f}%")
    label.setStyleSheet(f"color: {color}; background: transparent; font-weight: 600;")

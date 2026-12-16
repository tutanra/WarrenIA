"""Página del panel: Dow Jones y Nasdaq en mapas separados."""

from __future__ import annotations

from datetime import datetime

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QSplitter, QVBoxLayout, QWidget

from warrenia.dashboard.model import (
    IndexLevel,
    MarketBook,
    MarketPulse,
    cap_weighted_change,
    largest_quotes,
    market_pulse,
)
from warrenia.ui.formatters import points
from warrenia.domain.calendar import as_ny
from warrenia.domain.clocks import describe_clocks
from warrenia.ui.heatmap import HeatMap
from warrenia.ui.session_hours import SessionHours
from warrenia.ui.theme import current_palette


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
            "El mapa de Nasdaq muestra el Nasdaq 100."
        )
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        self.hint.setMinimumWidth(0)
        self.hint.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self._build_clocks())
        self.sessions = SessionHours()
        layout.addWidget(self.sessions)
        layout.addWidget(self.hint)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        (
            self.dow_title,
            self.dow_level,
            self.dow_change,
            self.dow_bar,
            self.dow_breadth,
            self.dow_detail,
            self.dow_map,
            dow_card,
        ) = _market_card("Dow Jones")
        (
            self.nasdaq_title,
            self.nasdaq_level,
            self.nasdaq_change,
            self.nasdaq_bar,
            self.nasdaq_breadth,
            self.nasdaq_detail,
            self.nasdaq_map,
            nasdaq_card,
        ) = _market_card("Nasdaq 100")
        splitter.addWidget(dow_card)
        splitter.addWidget(nasdaq_card)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter, 1)
        self.status = QLabel("Sin cotizaciones guardadas.")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        self.status.setMinimumWidth(0)
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.status)
        self._book: MarketBook | None = None
        self._clock = QTimer(self)
        self._clock.setInterval(1000)
        self._clock.timeout.connect(self._tick)
        self._clock.start()
        self._tick()
        self.refresh_theme()

    def _build_clocks(self) -> QWidget:
        frame = QFrame()
        frame.setObjectName("clockStrip")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(14, 10, 14, 10)
        self.ny_clock = QLabel("")
        self.ny_clock.setObjectName("phaseTitle")
        self.local_clock = QLabel("")
        self.local_clock.setObjectName("phaseTitle")
        layout.addWidget(self.ny_clock)
        layout.addStretch(1)
        layout.addWidget(self.local_clock)
        return frame

    def _tick(self) -> None:
        moment = datetime.now().astimezone()
        ny, local = describe_clocks(moment)
        self.ny_clock.setText(ny)
        self.local_clock.setText(local)
        self.sessions.set_moment(moment)

    def set_status(self, text: str) -> None:
        self.status.setText(text)

    def set_book(self, book: MarketBook | None) -> None:
        self._book = book
        if book is None or not book.quotes:
            self.dow_map.set_quotes([])
            self.nasdaq_map.set_quotes([])
            _paint_index(self.dow_level, self.dow_change, None, None)
            _paint_index(self.nasdaq_level, self.nasdaq_change, None, None)
            _paint_pulse(self.dow_bar, self.dow_breadth, self.dow_detail, market_pulse([]))
            _paint_pulse(self.nasdaq_bar, self.nasdaq_breadth, self.nasdaq_detail, market_pulse([]))
            self.status.setText("Sin cotizaciones guardadas.")
            return
        dow = [quote for quote in book.quotes.values() if "dow" in quote.markets]
        nasdaq = [quote for quote in book.quotes.values() if "nasdaq100" in quote.markets]
        if not nasdaq:
            nasdaq = [quote for quote in book.quotes.values() if "nasdaq" in quote.markets]
        shown_dow = largest_quotes(dow)
        shown_nasdaq = largest_quotes(nasdaq)
        self.dow_map.set_quotes(shown_dow)
        self.nasdaq_map.set_quotes(shown_nasdaq)
        _paint_index(self.dow_level, self.dow_change, book.indexes.get("dow"), cap_weighted_change(shown_dow))
        _paint_index(
            self.nasdaq_level,
            self.nasdaq_change,
            book.indexes.get("nasdaq"),
            cap_weighted_change(shown_nasdaq),
        )
        _paint_pulse(self.dow_bar, self.dow_breadth, self.dow_detail, market_pulse(shown_dow))
        _paint_pulse(self.nasdaq_bar, self.nasdaq_breadth, self.nasdaq_detail, market_pulse(shown_nasdaq))
        stamp = book.updated_at
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=as_ny().tzinfo)
        ny_time = as_ny(stamp).strftime("%H:%M")
        local_time = stamp.astimezone().strftime("%H:%M")
        self.status.setText(
            f"Actualizado a las {ny_time} en Nueva York y a las {local_time} en hora local. "
            f"Dow Jones {_shown(len(shown_dow), len(dow))}, "
            f"Nasdaq 100 {_shown(len(shown_nasdaq), len(nasdaq))}. "
            "Se renueva cada 5 minutos."
        )

    def refresh_theme(self) -> None:
        palette = current_palette()
        self.dow_map.set_canvas(palette.window)
        self.nasdaq_map.set_canvas(palette.window)
        self.dow_map.apply_scale()
        self.nasdaq_map.apply_scale()
        self.dow_bar.apply_palette()
        self.nasdaq_bar.apply_palette()
        self.sessions.apply_scale()
        self.set_book(self._book)


def _shown(visible: int, total: int) -> str:
    if visible < total:
        return f"{visible} de {total} valores"
    return f"{total} valores"


def _market_card(
    title: str,
) -> tuple[QLabel, QLabel, QLabel, "_BreadthBar", QLabel, QLabel, HeatMap, QFrame]:
    card = QFrame()
    card.setObjectName("tableCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(12, 10, 12, 12)
    layout.setSpacing(6)
    header = QHBoxLayout()
    header.setSpacing(8)
    name = QLabel(title)
    name.setObjectName("phaseTitle")
    level = QLabel("")
    change = QLabel("—")
    header.addWidget(name)
    header.addStretch(1)
    header.addWidget(level)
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
    return name, level, change, bar, breadth, detail, heat, card


class _BreadthBar(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(8)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(2)
        self.up = _swatch(current_palette().gain)
        self.flat = _swatch(current_palette().flat)
        self.down = _swatch(current_palette().loss)
        self._layout.addWidget(self.up)
        self._layout.addWidget(self.flat)
        self._layout.addWidget(self.down)
        self.apply_palette()

    def apply_palette(self) -> None:
        palette = current_palette()
        self.up.setStyleSheet(_swatch_style(palette.gain))
        self.flat.setStyleSheet(_swatch_style(palette.flat))
        self.down.setStyleSheet(_swatch_style(palette.loss))

    def set_counts(self, rising: int, flat: int, falling: int) -> None:
        for widget, count in ((self.up, rising), (self.flat, flat), (self.down, falling)):
            widget.setVisible(count > 0)
            self._layout.setStretchFactor(widget, count)


def _swatch(color: str) -> QFrame:
    frame = QFrame()
    frame.setStyleSheet(_swatch_style(color))
    return frame


def _swatch_style(color: str) -> str:
    return f"background: {color}; border-radius: 3px;"


def _paint_pulse(bar: _BreadthBar, breadth: QLabel, detail: QLabel, pulse: MarketPulse) -> None:
    bar.set_counts(pulse.rising, pulse.flat, pulse.falling)
    if pulse.rising + pulse.falling + pulse.flat == 0:
        breadth.setText("—")
        detail.setText("")
        return
    palette = current_palette()
    parts = [f'<span style="color:{palette.gain}">{pulse.rising_pct}% en verde</span>']
    if pulse.flat_pct:
        parts.append(f'<span style="color:{palette.muted}">{pulse.flat_pct}% sin cambio</span>')
    parts.append(f'<span style="color:{palette.loss}">{pulse.falling_pct}% en rojo</span>')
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


def _paint_index(
    level: QLabel,
    change: QLabel,
    index: IndexLevel | None,
    fallback: float | None,
) -> None:
    """El nivel del índice queda a la izquierda de su variación. Sin cotización, solo el respaldo."""
    if index is None:
        level.clear()
        level.hide()
        _paint_change(change, fallback)
        return
    palette = current_palette()
    level.show()
    level.setText(points(index.price))
    level.setStyleSheet(f"color: {palette.text}; background: transparent; font-weight: 600;")
    _paint_change(change, index.change_pct)


def _paint_change(label: QLabel, change: float | None) -> None:
    palette = current_palette()
    if change is None:
        label.setText("—")
        label.setStyleSheet(f"color: {palette.muted}; background: transparent; font-weight: 600;")
        return
    if change > 0.05:
        color = palette.gain
    elif change < -0.05:
        color = palette.loss
    else:
        color = palette.muted
    label.setText(f"{change:+.2f}%")
    label.setStyleSheet(f"color: {color}; background: transparent; font-weight: 600;")

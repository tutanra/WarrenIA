"""Recorrido de precio de una compra simulada."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QWidget

from warrenia.ui.theme import current_palette, px


def _footer() -> float:
    return float(px(30))


class CourseChart(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._series: list[float] = []
        self._buy: float | None = None
        self._bought: float | None = None
        self._current: float | None = None
        self._currency = ""
        self.setStyleSheet("background: transparent;")
        self.apply_scale()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_course(
        self,
        series: list[float],
        buy_price: float | None,
        bought: float | None = None,
        current: float | None = None,
        currency: str = "",
    ) -> None:
        self._series = list(series)
        self._buy = buy_price
        self._bought = bought
        self._current = current
        self._currency = currency
        self.update()

    def apply_scale(self) -> None:
        self.setMinimumHeight(px(108))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        series = self._series
        if len(series) < 2:
            painter.setPen(QColor(current_palette().guide))
            area = self.rect()
            if self._bought is not None or self._current is not None:
                area.setHeight(max(0, area.height() - int(_footer())))
            painter.drawText(area, Qt.AlignmentFlag.AlignCenter, "Sin recorrido")
            self._paint_amounts(painter)
            painter.end()
            return
        buy = self._buy if self._buy and self._buy > 0 else series[0]
        low = min(min(series), buy)
        high = max(max(series), buy)
        span = high - low or 1.0
        pad = 6.0
        width = float(self.width())
        height = float(self.height())
        footer = _footer() if self._bought is not None or self._current is not None else 0.0
        plot_bottom = height - pad - footer

        def xpos(index: int) -> float:
            return pad + index / (len(series) - 1) * (width - 2 * pad)

        def ypos(value: float) -> float:
            return pad + (high - value) / span * (plot_bottom - pad)

        palette = current_palette()
        guide = ypos(buy)
        painter.setPen(QPen(QColor(palette.guide), 1, Qt.PenStyle.DashLine))
        painter.drawLine(QPointF(pad, guide), QPointF(width - pad, guide))
        color = QColor(palette.gain if series[-1] >= buy else palette.loss)
        path = QPainterPath(QPointF(xpos(0), ypos(series[0])))
        for index in range(1, len(series)):
            path.lineTo(xpos(index), ypos(series[index]))
        fill = QPainterPath(path)
        fill.lineTo(xpos(len(series) - 1), plot_bottom)
        fill.lineTo(xpos(0), plot_bottom)
        fill.closeSubpath()
        tint = QColor(color)
        tint.setAlpha(48)
        painter.fillPath(fill, tint)
        painter.setPen(QPen(color, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(path)
        painter.setBrush(color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(xpos(len(series) - 1), ypos(series[-1])), 3.5, 3.5)
        self._paint_amounts(painter)
        painter.end()

    def _paint_amounts(self, painter: QPainter) -> None:
        if self._bought is None and self._current is None:
            return
        palette = current_palette()
        font = QFont(painter.font())
        font.setPixelSize(px(11))
        painter.setFont(font)
        width = float(self.width())
        height = float(self.height())
        footer = _footer()
        area = QRectF(px(6), height - footer, width - px(12), footer)
        painter.setPen(QColor(palette.muted))
        painter.drawText(
            QRectF(area.left(), area.top(), area.width(), px(14)),
            int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
            f"Compra {_money(self._bought, self._currency)}",
        )
        if self._current is None or self._bought is None or self._current == self._bought:
            tone = palette.muted
        elif self._current > self._bought:
            tone = palette.gain
        else:
            tone = palette.loss
        painter.setPen(QColor(tone))
        painter.drawText(
            QRectF(area.left(), area.top() + px(14), area.width(), px(14)),
            int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
            f"Actual {_money(self._current, self._currency)}",
        )


def _money(value: float | None, currency: str = "") -> str:
    if value is None:
        return "—"
    text = f"{value:,.2f}"
    return f"{text} {currency}" if currency else text

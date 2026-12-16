"""Velas japonesas con volumen, el formato habitual de un valor."""

from __future__ import annotations

import pandas as pd
from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPen
from PyQt6.QtWidgets import QPushButton, QWidget

from warrenia.simulation.candles import axis_marks
from warrenia.ui.theme import current_palette, px


class CandleChart(QWidget):
    fit_requested = pyqtSignal()

    def __init__(self, compact: bool = False, expandable: bool = False) -> None:
        super().__init__()
        self._compact = compact
        self._frame = pd.DataFrame()
        self._buy: float | None = None
        self._status = ""
        self._caption = ""
        self._interval = "1d"
        self._range = "actual"
        self.fit_button: QPushButton | None = None
        if expandable:
            button = QPushButton(self)
            button.setObjectName("chartFit")
            button.setFlat(True)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(self.fit_requested.emit)
            self.fit_button = button
        self.setStyleSheet("background: transparent;")
        self.apply_scale()

    def set_fit(self, icon: QIcon, tip: str) -> None:
        if self.fit_button is None:
            return
        self.fit_button.setIcon(icon)
        self.fit_button.setIconSize(QSize(px(18), px(18)))
        self.fit_button.setToolTip(tip)
        self._place_fit_button()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._place_fit_button()

    def _place_fit_button(self) -> None:
        button = self.fit_button
        if button is None:
            return
        side = px(28)
        margin = px(4)
        button.setFixedSize(side, side)
        button.setIconSize(QSize(px(18), px(18)))
        # Debajo de la primera línea de precios, a la izquierda del eje.
        line = px(22 if self._caption else 8)
        button.move(max(margin, self.width() - px(56) - side - margin), line + px(8))
        button.raise_()

    def apply_scale(self) -> None:
        if self._compact:
            self.setMinimumHeight(px(12))
            self.setMinimumWidth(0)
        else:
            self.setMinimumHeight(px(220))
        self._place_fit_button()
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        if self._compact:
            return QSize(px(120), px(36))
        return super().sizeHint()

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        if self._compact:
            return QSize(0, px(12))
        return super().minimumSizeHint()

    def set_status(self, text: str) -> None:
        self._status = text
        self._caption = ""
        self._frame = pd.DataFrame()
        self._place_fit_button()
        self.update()

    def set_candles(
        self,
        frame: pd.DataFrame,
        buy_price: float | None,
        caption: str = "",
        interval: str = "1d",
        range_id: str = "actual",
    ) -> None:
        self._frame = frame if frame is not None else pd.DataFrame()
        self._buy = buy_price
        self._caption = caption
        self._interval = interval
        self._range = range_id
        self._status = "" if not self._frame.empty else "Sin velas en ese rango."
        self._place_fit_button()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette = current_palette()
        if self._frame.empty:
            painter.setPen(QColor(palette.muted))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._status or "Sin velas en ese rango.")
            painter.end()
            return
        frame = self._frame
        count = len(frame)
        lows = [float(value) for value in frame["low"]]
        highs = [float(value) for value in frame["high"]]
        low = min(lows)
        high = max(highs)
        if self._buy is not None and self._buy > 0:
            low = min(low, self._buy)
            high = max(high, self._buy)
        span = high - low or 1.0
        compact = self._compact
        right_axis = 0.0 if compact else float(px(56))
        time_axis = 0.0 if compact else float(px(18))
        volume_share = 0.0 if compact else 0.22
        left = float(px(3 if compact else 8))
        top = float(px(2 if compact else (22 if self._caption else 8)))
        plot_right = float(self.width()) - right_axis
        plot_bottom = float(self.height()) - time_axis
        price_bottom = top + (plot_bottom - top) * (1 - volume_share)
        volume_top = price_bottom + (0 if compact else px(8))
        edge = float(px(4)) if compact else 0.0
        plot_top = top + edge
        plot_floor = max(price_bottom - edge, plot_top + 1.0)
        slot = (plot_right - left) / max(count, 1)

        def ypos(value: float) -> float:
            return plot_top + (high - value) / span * (plot_floor - plot_top)

        def xpos(index: int) -> float:
            return left + (index + 0.5) * slot

        if not compact:
            painter.setPen(QPen(QColor(palette.line), 1))
            for value in (high, (high + low) / 2, low):
                y = ypos(value)
                painter.drawLine(QPointF(left, y), QPointF(plot_right, y))
                painter.setPen(QColor(palette.muted))
                painter.drawText(
                    QRectF(plot_right + px(4), y - px(8), right_axis - px(6), px(16)),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    f"{value:,.2f}",
                )
                painter.setPen(QPen(QColor(palette.line), 1))

        guide = ypos(self._buy) if self._buy is not None and self._buy > 0 else None
        volumes = [] if compact or "volume" not in frame else [float(value) for value in frame["volume"]]
        peak = max(volumes) if volumes else 1.0
        body = min(float(px(6 if compact else 16)), max(1.0, slot * 0.72))
        for index in range(count):
            open_ = float(frame["open"].iloc[index])
            close = float(frame["close"].iloc[index])
            color = QColor(palette.gain if close >= open_ else palette.loss)
            x = xpos(index)
            painter.setPen(QPen(color, 1.2))
            painter.drawLine(QPointF(x, ypos(float(frame["high"].iloc[index]))), QPointF(x, ypos(float(frame["low"].iloc[index]))))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            y_open = ypos(open_)
            y_close = ypos(close)
            top_body = min(y_open, y_close)
            height = max(abs(y_close - y_open), 1.0)
            painter.drawRect(QRectF(x - body / 2, top_body, body, height))
            if volumes:
                bar = (volumes[index] / peak) * (plot_bottom - volume_top)
                tint = QColor(color)
                tint.setAlpha(140)
                painter.setBrush(tint)
                painter.drawRect(QRectF(x - body / 2, plot_bottom - bar, body, bar))

        if compact:
            if guide is not None:
                painter.setPen(QPen(_subtle_blue(), 1.15, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
                painter.drawLine(QPointF(left, guide), QPointF(plot_right, guide))
            painter.end()
            return

        if guide is not None:
            painter.setPen(QPen(QColor(palette.accent), 1.4, Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(left, guide), QPointF(plot_right, guide))
            painter.setPen(QColor(palette.accent))
            tag = f"Compra {self._buy:,.2f}"
            tag_top = guide - px(16) if guide - px(16) > top else guide + 2
            painter.drawText(
                QRectF(left + 2, tag_top, px(130), px(14)),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                tag,
            )

        painter.setPen(QColor(palette.muted))
        font = QFont(painter.font())
        font.setPixelSize(px(10))
        painter.setFont(font)
        marks = axis_marks(frame.index, self._range, self._interval)
        placed: list[tuple[float, float, int, str]] = []
        for index, label in marks:
            width = painter.fontMetrics().horizontalAdvance(label) + 8
            origin = min(max(xpos(index) - width / 2, left), plot_right - width)
            placed.append((origin, width, index, label))
        visible: list[tuple[float, float, int, str]] = []
        for origin, width, index, label in placed:
            if visible and origin < visible[-1][0] + visible[-1][1] + 4:
                continue
            visible.append((origin, width, index, label))
        if placed and (not visible or visible[-1][2] != placed[-1][2]):
            origin, width, index, label = placed[-1]
            while visible and origin < visible[-1][0] + visible[-1][1] + 4:
                visible.pop()
            visible.append((origin, width, index, label))
        for origin, width, _index, label in visible:
            painter.drawText(QRectF(origin, plot_bottom + 2, width, px(14)), Qt.AlignmentFlag.AlignCenter, label)
        if self._caption:
            painter.drawText(
                QRectF(left, 0, plot_right - left, px(16)),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._caption,
            )
        painter.end()


def _subtle_blue() -> QColor:
    """Azul apagado, legible en tema claro y oscuro."""
    color = QColor("#7AA3BF" if current_palette().kind == "Oscuro" else "#5E86A3")
    color.setAlpha(165)
    return color

"""Franja del día con la apertura de Dow Jones y Nasdaq y la hora actual."""

from __future__ import annotations

from datetime import datetime

from PyQt6.QtCore import QPointF, QRectF, Qt, QSize
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from warrenia.domain.calendar import as_ny
from warrenia.domain.sessions import CLOSE, MARKETS, OPEN, day_fraction, session_fraction, session_state
from warrenia.ui.theme import current_palette

_STATE = {
    "open": "Abierto",
    "before": "Antes de abrir",
    "after": "Cerrado",
    "weekend": "Fin de semana",
}


class SessionHours(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._moment = datetime.now().astimezone()
        self.setMinimumHeight(58)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(0, 58)

    def set_moment(self, moment: datetime) -> None:
        self._moment = moment
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette = current_palette()
        state = session_state(self._moment)
        mark = day_fraction(self._moment)
        open_at = session_fraction(OPEN)
        close_at = session_fraction(CLOSE)
        clock = as_ny(self._moment).strftime("%H:%M")
        gap = 18.0
        count = len(MARKETS)
        column_width = max((float(self.width()) - gap * (count - 1)) / count, 1)
        for index, name in enumerate(MARKETS):
            self._paint_column(
                painter,
                palette,
                name,
                state,
                mark,
                open_at,
                close_at,
                clock,
                index * (column_width + gap),
                column_width,
            )
        painter.end()

    def _paint_column(
        self,
        painter: QPainter,
        palette,
        name: str,
        state: str,
        mark: float,
        open_at: float,
        close_at: float,
        clock: str,
        origin: float,
        width: float,
    ) -> None:
        label_width = 108.0
        track_left = origin + label_width + 8
        track_right = max(origin + width - 4, track_left + 1)
        track_width = track_right - track_left
        center = self.height() * 0.56
        track_height = 8.0

        name_font = QFont(painter.font())
        name_font.setPixelSize(13)
        name_font.setBold(True)
        painter.setFont(name_font)
        painter.setPen(QColor(palette.text))
        painter.drawText(
            QRectF(origin, 4, label_width, 18),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            name,
        )
        state_font = QFont(painter.font())
        state_font.setPixelSize(11)
        state_font.setBold(False)
        painter.setFont(state_font)
        painter.setPen(QColor(palette.gain if state == "open" else palette.muted))
        painter.drawText(
            QRectF(origin, 22, label_width, 16),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            _STATE[state],
        )

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(palette.line))
        painter.drawRoundedRect(QRectF(track_left, center - track_height / 2, track_width, track_height), 4, 4)
        session_color = palette.disabled if state == "weekend" else palette.accent
        painter.setBrush(QColor(session_color))
        painter.drawRoundedRect(
            QRectF(
                track_left + open_at * track_width,
                center - track_height / 2,
                (close_at - open_at) * track_width,
                track_height,
            ),
            4,
            4,
        )

        hour_font = QFont(state_font)
        hour_font.setPixelSize(10)
        painter.setFont(hour_font)
        painter.setPen(QColor(palette.muted))
        self._place(painter, "9:30", track_left + open_at * track_width, center + 8, track_left, track_right)
        self._place(painter, "16:00", track_left + close_at * track_width, center + 8, track_left, track_right)

        marker_x = track_left + min(max(mark, 0.0), 1.0) * track_width
        color = QColor(palette.accent if state == "open" else palette.text)
        painter.setPen(QPen(color, 1.6))
        painter.drawLine(QPointF(marker_x, center - 12), QPointF(marker_x, center + 6))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(marker_x, center), 4.5, 4.5)
        painter.setPen(color)
        painter.setFont(state_font)
        self._place(painter, clock, marker_x, 1, track_left, track_right)

    def _place(self, painter: QPainter, text: str, center: float, top: float, left: float, right: float) -> None:
        width = float(painter.fontMetrics().horizontalAdvance(text) + 2)
        origin = min(max(center - width / 2, left), max(right - width, left))
        painter.drawText(
            QRectF(origin, top, width, 14),
            int(Qt.AlignmentFlag.AlignCenter),
            text,
        )

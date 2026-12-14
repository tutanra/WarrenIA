"""Icono de actualizar cotizaciones."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap


def refresh_icon(color: str = "#E8E6E3") -> QIcon:
    pixmap = QPixmap(18, 18)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color))
    pen.setWidthF(1.8)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.drawArc(2, 2, 14, 14, 40 * 16, 280 * 16)
    painter.drawLine(13, 3, 16, 6)
    painter.drawLine(13, 3, 10, 6)
    painter.end()
    return QIcon(pixmap)

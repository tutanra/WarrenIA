"""Iconos de la ventana y de actualizar cotizaciones."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QIcon, QImage, QPainter, QPen, QPixmap

_TASKBAR_ID = "WarrenIA.WarrenIA.1"


def use_windows_taskbar() -> None:
    """Windows usa el icono de Python en la barra si el proceso no tiene identidad propia."""
    if sys.platform != "win32":
        return
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(_TASKBAR_ID)


def app_icon() -> QIcon:
    """W verde sobre grafito, el icono de la aplicación."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        path = Path(meipass) / "warrenia" / "ui" / "icon.png"
    else:
        path = Path(__file__).resolve().with_name("icon.png")
    image = QImage(str(path))
    icon = QIcon()
    if image.isNull():
        return QIcon(str(path))
    for size in (16, 24, 32, 48, 64, 256):
        scaled = image.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        icon.addPixmap(QPixmap.fromImage(scaled))
    return icon


def chart_fit_icon(color: str, expanded: bool) -> QIcon:
    """Esquinas abiertas para ampliar, o las dos ventanas para restaurar."""
    pixmap = QPixmap(16, 16)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color))
    pen.setWidthF(1.35)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    if expanded:
        painter.drawLine(7, 2, 14, 2)
        painter.drawLine(14, 2, 14, 9)
        painter.drawLine(7, 2, 7, 6)
        painter.drawRect(2, 6, 8, 8)
    else:
        for x, y, dx, dy in ((2, 2, 1, 1), (13, 2, -1, 1), (2, 13, 1, -1), (13, 13, -1, -1)):
            painter.drawLine(x, y, x + dx * 4, y)
            painter.drawLine(x, y, x, y + dy * 4)
    painter.end()
    return QIcon(pixmap)


def copy_icon(color: str = "#E8E6E3") -> QIcon:
    """Dos hojas superpuestas, el icono de copiar."""
    pixmap = QPixmap(16, 16)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color))
    pen.setWidthF(1.35)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawLine(6, 2, 13, 2)
    painter.drawLine(13, 2, 13, 9)
    painter.drawLine(6, 2, 6, 5)
    painter.drawRect(2, 5, 8, 8)
    painter.end()
    return QIcon(pixmap)


def check_icon(color: str = "#E8E6E3") -> QIcon:
    pixmap = QPixmap(16, 16)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color))
    pen.setWidthF(1.6)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.drawLine(3, 8, 7, 12)
    painter.drawLine(7, 12, 13, 4)
    painter.end()
    return QIcon(pixmap)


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

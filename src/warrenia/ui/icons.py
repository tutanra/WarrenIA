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

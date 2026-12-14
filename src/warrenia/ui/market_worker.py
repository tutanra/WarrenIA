"""Hilo que descarga el panel sin bloquear la ventana."""

from __future__ import annotations

from PyQt6.QtCore import QThread, pyqtSignal

from warrenia.dashboard.fetch import fetch_market_book


class MarketWorker(QThread):
    finished_ok = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, symbols: list[str]) -> None:
        super().__init__()
        self.symbols = symbols

    def run(self) -> None:
        try:
            self.finished_ok.emit(fetch_market_book(self.symbols))
        except Exception as exc:
            self.failed.emit(str(exc))

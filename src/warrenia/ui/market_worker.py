"""Hilo que descarga el panel sin bloquear la ventana."""

from __future__ import annotations

from PyQt6.QtCore import QThread, pyqtSignal

from warrenia.dashboard.fetch import fetch_market_book, patch_book
from warrenia.dashboard.model import MarketBook


class MarketWorker(QThread):
    preview = pyqtSignal(object)
    finished_ok = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, symbols: list[str], book: MarketBook | None = None) -> None:
        super().__init__()
        self.symbols = symbols
        self.book = book

    def run(self) -> None:
        early = None
        try:
            if self.book is not None and self.symbols:
                early = patch_book(self.book, self.symbols)
                if early is not None:
                    self.preview.emit(early)
        except Exception:
            early = None
        try:
            self.finished_ok.emit(fetch_market_book(self.symbols, previous=early or self.book))
        except Exception as exc:
            self.failed.emit(str(exc))

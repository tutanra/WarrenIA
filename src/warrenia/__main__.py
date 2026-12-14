"""Arranque de la ventana de WarrenIA."""

from __future__ import annotations

import sys


def main() -> None:
    from PyQt6.QtWidgets import QApplication

    from warrenia.ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("WarrenIA")
    window = MainWindow()
    window.begin_market_updates()
    window.show()
    raise SystemExit(app.exec())


if __name__ == "__main__":
    main()

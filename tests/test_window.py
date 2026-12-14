"""La ventana se construye con las seis fases y los filtros iniciales."""

from __future__ import annotations

import os

import pytest


def test_window_opens_with_the_default_screen() -> None:
    pytest.importorskip("PyQt6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication

    from warrenia.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    assert window.windowTitle() == "WarrenIA"
    assert len(window.cards) == 6
    assert window.dow_box.isChecked()
    assert window.nasdaq_box.isChecked()
    assert window.cap_input.value() == 2000
    assert window.volume_input.value() == 1_000_000
    assert window.run_button.text() == "Ejecutar"
    assert window.dashboard_nav.text() == "Dashboard"
    assert window.export_nav.text() == "Exportación"
    assert window.simulation_nav.text() == "Simulación"
    assert window.stack.currentWidget() is window.dashboard
    assert window.destination_edit.text().endswith("exports")
    window._show_page("simulation")
    assert window.stack.currentWidget() is window.simulation
    assert window.simulation.buy_button.text() == "Comprar"
    window._show_page("export")
    assert window.table.columnCount() == 23
    assert "Listo." in window.log.toPlainText()
    window.close()
    app.processEvents()

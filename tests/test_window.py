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
    assert window.settings_nav.text() == "Configuración"
    assert window.stack.currentWidget() is window.dashboard
    window._show_page("settings")
    assert window.stack.currentWidget() is window.settings_page
    assert window.destination_edit.text().endswith("exports")
    window._show_page("simulation")
    assert window.stack.currentWidget() is window.simulation
    assert window.simulation.buy_button.text() == "Comprar"
    assert window.simulation.buy_date.displayFormat() == "dd/MM/yyyy"
    assert window.simulation.buy_time.displayFormat() == "HH:mm"
    assert window.simulation.use_purchase_amount.text() == "Importe de la compra"
    assert not window.simulation.use_purchase_amount.isChecked()
    assert not window.simulation.purchase_amount.isVisible()
    assert window.simulation._purchase_default() == window.simulation.amount.value()
    assert window.simulation._interval_buttons["1d"].isChecked()
    assert window.simulation._range_buttons["actual"].isChecked()
    assert window.simulation._range_buttons["5y"].text() == "5 años"
    window.simulation._chart_range = "5y"
    window.simulation._choose_interval("5m")
    assert window.simulation._chart_range == "1mo"
    assert not window.simulation._range_buttons["6mo"].isEnabled()
    assert window.simulation._range_buttons["1mo"].isEnabled()
    assert window.simulation._interval_buttons["1h"].text() == "1 hora"
    window.simulation._chart_range = "5y"
    window.simulation._choose_interval("1h")
    assert window.simulation._chart_range == "1y"
    assert not window.simulation._range_buttons["5y"].isEnabled()
    window._show_page("export")
    assert window.table.columnCount() == 23
    assert "Listo." in window.log.toPlainText()
    window.close()
    app.processEvents()

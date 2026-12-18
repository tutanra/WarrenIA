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
    assert not window.windowIcon().isNull()
    assert not window.windowIcon().pixmap(32, 32).isNull()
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
    assert window.export_button.isHidden()
    window._show_page("simulation")
    assert window.stack.currentWidget() is window.simulation
    assert window.simulation.buy_button.text() == "Comprar"
    assert window.simulation.edit_button.text() == "Modificar"
    assert window.simulation.delete_button.text() == "Borrar"
    assert window.simulation.currency.currentText() == "USD"
    assert [window.simulation.currency.itemText(index) for index in range(window.simulation.currency.count())] == [
        "USD",
        "EUR",
        "GBP",
    ]
    from datetime import datetime

    from warrenia.domain.calendar import NY
    from warrenia.simulation.portfolio import Position
    from warrenia.ui.simulation_page import _EditPosition

    sample = Position(
        "AAPL",
        "Apple",
        1000,
        10,
        100,
        datetime(2026, 12, 11, 16, tzinfo=NY).date(),
        datetime(2026, 12, 11, 16, tzinfo=NY),
    )
    dialog = _EditPosition(sample, window)
    assert dialog.windowTitle() == "Modificar AAPL"
    assert dialog.shares() == 10
    assert dialog.price() == 100
    dialog.close()
    if window.simulation._cards:
        from PyQt6.QtWidgets import QPushButton

        texts = {button.text() for button in window.simulation._cards[0].findChildren(QPushButton)}
        assert {"Modificar", "Borrar"} <= texts
    assert window.simulation.buy_date.displayFormat() == "dd/MM/yyyy"
    assert window.simulation.buy_time.displayFormat() == "HH:mm"
    assert window.simulation.use_purchase_amount.text() == "Importe de la compra"
    assert not window.simulation.use_purchase_amount.isChecked()
    assert not window.simulation.amount.isHidden()
    assert window.simulation.share_count.isHidden()
    assert window.simulation.buy_price.isHidden()
    assert window.simulation._purchase_default() == window.simulation.amount.value()
    window.simulation.use_purchase_amount.setChecked(True)
    assert window.simulation.amount.isHidden()
    assert not window.simulation.share_count.isHidden()
    assert not window.simulation.buy_price.isHidden()
    window.simulation.use_purchase_amount.setChecked(False)
    assert window.simulation._interval_buttons["1d"].isChecked()
    assert window.simulation._range_buttons["actual"].isChecked()
    assert window.simulation._range_buttons["5y"].text() == "5 años"
    window.simulation._chart_range = "5y"
    window.simulation._choose_interval("5m")
    assert window.simulation._chart_range == "1mo"
    assert not window.simulation._range_buttons["6mo"].isEnabled()
    assert window.simulation._range_buttons["1mo"].isEnabled()
    assert window.settings_page.scale_slider.minimum() == 80
    assert window.settings_page.scale_slider.maximum() == 150
    assert window.settings_page.scale_slider.singleStep() == 10
    assert window.settings_page.scale_slider.value() == round(window.settings.ui_scale * 100)
    from PyQt6.QtWidgets import QPushButton

    labels = {button.text() for button in window.settings_page.findChildren(QPushButton)}
    assert "Exportar" in labels
    assert "Importar" in labels
    assert [(slot.interval, slot.range_id) for slot in window.simulation._overviews] == [
        ("1h", "1mo"),
        ("1d", "6mo"),
        ("1d", "1y"),
        ("1wk", "5y"),
    ]
    assert [slot.caption.text() for slot in window.simulation._overviews] == [
        "1 hora · 1 mes",
        "1 día · 6 meses",
        "1 día · 1 año",
        "1 sem · 5 años",
    ]
    column = window.simulation._overview_column
    gaps = window.simulation._overview_gaps
    slots = window.simulation._overviews
    assert len(gaps) == 3
    gap_height = gaps[0].minimumHeight()
    assert gap_height > 0
    assert all(gap.minimumHeight() == gap.maximumHeight() == gap_height for gap in gaps)
    for slot in slots:
        assert slot.minimumHeight() == slot.maximumHeight()
        assert slot.minimumHeight() > 0
    one = slots[0].maximumHeight()
    two = one + gap_height + slots[1].maximumHeight()
    assert column.visible_count(one) == 1
    assert column.visible_count(two - 1) == 1
    assert column.visible_count(two) == 2
    assert column.visible_count(10**6) == 4
    assert column.visible_count(0) == 0
    window.simulation._overviews[3].clicked.emit("1wk", "5y")
    assert window.simulation._interval == "1wk"
    assert window.simulation._chart_range == "5y"
    assert window.simulation._interval_buttons["1wk"].isChecked()
    assert window.simulation._range_buttons["5y"].isChecked()
    assert window.simulation._overviews[3].property("selected")
    assert window.simulation._interval_buttons["1h"].text() == "1 hora"
    fit = window.simulation.detail_chart.fit_button
    assert fit is not None
    assert fit.toolTip() == "Ampliar la gráfica"
    assert not window.simulation.detail_facts.isHidden()
    fit.click()
    assert window.simulation.detail_facts.isHidden()
    assert fit.toolTip() == "Restaurar la gráfica"
    fit.click()
    assert not window.simulation.detail_facts.isHidden()
    window.simulation._chart_range = "5y"
    window.simulation._choose_interval("1h")
    assert window.simulation._chart_range == "1y"
    assert not window.simulation._range_buttons["5y"].isEnabled()
    window.resize(1280, 840)
    window.show()
    window._show_page("export")
    app.processEvents()
    sizes = window._export_split.sizes()
    assert abs(sizes[2] - sum(sizes) / 2) <= 24
    assert window.table.columnCount() == 23
    assert window.prompt_column.names.itemText(window.prompt_column.names.count() - 1) == "Plantilla por defecto"
    assert "Listo." in window.log.toPlainText()
    window.close()
    app.processEvents()

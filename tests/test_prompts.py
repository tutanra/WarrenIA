"""Plantillas de prompt: la de por defecto queda siempre al final."""

from __future__ import annotations

import os

from warrenia.ui.prompts import DEFAULT_PROMPT_NAME, DEFAULT_PROMPT_TEXT, prompt_rows
from warrenia.ui.settings_store import Settings, load_settings, save_settings


def test_default_template_stays_last_and_keeps_its_name() -> None:
    rows = prompt_rows([("Corta", "una"), ("Plantilla por defecto", "no cuenta"), ("Corta", "repite")], "editada")
    assert [(name, locked) for name, _text, locked in rows] == [("Corta", False), (DEFAULT_PROMPT_NAME, True)]
    assert rows[-1][1] == "editada"
    fresh = prompt_rows([], None)
    assert fresh == [(DEFAULT_PROMPT_NAME, DEFAULT_PROMPT_TEXT, True)]
    assert "swing trading" in DEFAULT_PROMPT_TEXT
    assert "Dato no disponible en el export" in DEFAULT_PROMPT_TEXT


def test_prompt_settings_roundtrip(tmp_path) -> None:
    path = tmp_path / "configuracion.json"
    save_settings(
        Settings(theme="nord", ui_scale=1.2, prompts=[("Corta", "una")], default_prompt="editada"),
        path,
    )
    loaded = load_settings(path)
    assert loaded.prompts == [("Corta", "una")]
    assert loaded.default_prompt == "editada"
    path.write_text(
        '{"theme": "grafito", "prompts": [{"name": " Plantilla por defecto ", "text": "x"}, {"name": "Otra", "text": "y"}]}',
        encoding="utf-8",
    )
    cleaned = load_settings(path)
    assert cleaned.prompts == [("Otra", "y")]
    assert cleaned.default_prompt is None


def test_prompt_column_edits_text_and_locks_the_default() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import pytest

    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication

    from warrenia.ui.prompt_column import PromptColumn

    app = QApplication.instance() or QApplication([])
    settings = Settings(prompts=[("Corta", "una")])
    saved: list[int] = []
    column = PromptColumn(settings, lambda: saved.append(1))
    assert column.names.count() == 2
    assert column.names.itemText(1) == DEFAULT_PROMPT_NAME
    column.names.setCurrentIndex(1)
    assert not column.delete_button.isEnabled()
    assert not column.rename_button.isEnabled()
    assert "5 mejores candidatas" in column.editor.toPlainText()
    column.editor.setPlainText("editada")
    assert settings.default_prompt == "editada"
    column.names.setCurrentIndex(0)
    assert column.delete_button.isEnabled()
    column.editor.setPlainText("otra vez")
    assert settings.prompts == [("Corta", "otra vez")]
    assert column.copy_button.text() == ""
    assert not column.copy_button.icon().isNull()
    column.copy_button.click()
    assert app.clipboard().text() == "otra vez"
    assert column.copy_button.text() == ""
    assert column.copy_button.toolTip() == "Copiado"
    assert saved
    column.close()
    app.processEvents()

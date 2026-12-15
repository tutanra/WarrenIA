"""Columna de plantillas de prompt en Exportación."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QSize, QTimer
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from warrenia.ui.icons import check_icon, copy_icon
from warrenia.ui.prompts import DEFAULT_PROMPT_NAME, DEFAULT_PROMPT_TEXT, prompt_rows
from warrenia.ui.settings_store import Settings
from warrenia.ui.theme import current_palette, px


class PromptColumn(QFrame):
    def __init__(self, settings: Settings, save: Callable[[], None]) -> None:
        super().__init__()
        self.settings = settings
        self._save = save
        self._loading = False
        self._copied = False
        self.setObjectName("promptCard")
        self.setMinimumWidth(px(220))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        title = QLabel("Prompt para IA")
        title.setObjectName("phaseTitle")
        hint = QLabel("La plantilla por defecto queda siempre al final.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        self.names = QComboBox()
        self.names.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.add_button = QPushButton("Añadir")
        self.rename_button = QPushButton("Modificar")
        self.delete_button = QPushButton("Borrar")
        self.copy_button = QPushButton()
        self.copy_button.setObjectName("icon")
        self.copy_button.setToolTip("Copia el texto del prompt al portapapeles.")
        self._paint_copy_icon()
        for button in (self.add_button, self.rename_button, self.delete_button, self.copy_button):
            button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.add_button.clicked.connect(self._add)
        self.rename_button.clicked.connect(self._rename)
        self.delete_button.clicked.connect(self._delete)
        self.copy_button.clicked.connect(self._copy)
        picker = QHBoxLayout()
        picker.setSpacing(6)
        picker.addWidget(self.names, 1)
        picker.addWidget(self.add_button)
        picker.addWidget(self.rename_button)
        picker.addWidget(self.delete_button)
        picker.addWidget(self.copy_button)
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Texto del prompt")
        self.notice = QLabel("")
        self.notice.setObjectName("muted")
        self.notice.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addLayout(picker)
        layout.addWidget(self.editor, 1)
        layout.addWidget(self.notice)
        self.names.currentIndexChanged.connect(self._show_row)
        self.editor.textChanged.connect(self._store_text)
        self._fill(len(self._rows()) - 1)

    def refresh_theme(self) -> None:
        self._paint_copy_icon()

    def _paint_copy_icon(self) -> None:
        color = current_palette().text
        icon = check_icon(color) if self._copied else copy_icon(color)
        self.copy_button.setIcon(icon)
        self.copy_button.setIconSize(QSize(px(16), px(16)))
        self.copy_button.setFixedSize(px(36), px(36))

    def _rows(self) -> list[tuple[str, str, bool]]:
        return prompt_rows(self.settings.prompts, self.settings.default_prompt)

    def _fill(self, select: int) -> None:
        rows = self._rows()
        self.names.blockSignals(True)
        self.names.clear()
        for name, _text, _locked in rows:
            self.names.addItem(name)
        index = select if 0 <= select < len(rows) else len(rows) - 1
        self.names.setCurrentIndex(index)
        self.names.blockSignals(False)
        self._show_row(index)

    def _show_row(self, index: int) -> None:
        rows = self._rows()
        if index < 0 or index >= len(rows):
            return
        _name, text, locked = rows[index]
        self._loading = True
        self.editor.setPlainText(text)
        self._loading = False
        self.rename_button.setEnabled(not locked)
        self.delete_button.setEnabled(not locked)
        self.notice.setText("La plantilla por defecto no se renombra ni se borra." if locked else "")

    def _store_text(self) -> None:
        if self._loading:
            return
        index = self.names.currentIndex()
        rows = self._rows()
        if index < 0 or index >= len(rows):
            return
        name, _text, locked = rows[index]
        text = self.editor.toPlainText()
        if locked:
            self.settings.default_prompt = None if text == DEFAULT_PROMPT_TEXT else text
        else:
            prompts = list(self.settings.prompts)
            prompts[index] = (name, text)
            self.settings.prompts = prompts
        self._save()

    def _copy(self) -> None:
        clipboard = QApplication.clipboard()
        if clipboard is None:
            return
        clipboard.setText(self.editor.toPlainText())
        self._copied = True
        self.copy_button.setToolTip("Copiado")
        self._paint_copy_icon()
        QTimer.singleShot(1200, self._clear_copied)

    def _clear_copied(self) -> None:
        self._copied = False
        self.copy_button.setToolTip("Copia el texto del prompt al portapapeles.")
        self._paint_copy_icon()

    def _add(self) -> None:
        name, ok = QInputDialog.getText(self, "Nueva plantilla", "Nombre")
        if not ok:
            return
        title = name.strip()
        if not title or any(item == title for item, _text, _locked in self._rows()):
            self.notice.setText("Elige un nombre que no esté ya en la lista.")
            return
        self.settings.prompts = [*self.settings.prompts, (title, "")]
        self._save()
        self.notice.setText("")
        self._fill(len(self.settings.prompts) - 1)

    def _rename(self) -> None:
        index = self.names.currentIndex()
        rows = self._rows()
        if index < 0 or index >= len(rows) or rows[index][2]:
            return
        current, text, _locked = rows[index]
        name, ok = QInputDialog.getText(self, "Modificar plantilla", "Nombre", text=current)
        if not ok:
            return
        title = name.strip()
        taken = {item for item, _text, _locked in rows}
        taken.discard(current)
        if not title or title in taken:
            self.notice.setText("Elige un nombre que no esté ya en la lista.")
            return
        prompts = list(self.settings.prompts)
        prompts[index] = (title, text)
        self.settings.prompts = prompts
        self._save()
        self.notice.setText("")
        self._fill(index)

    def _delete(self) -> None:
        index = self.names.currentIndex()
        rows = self._rows()
        if index < 0 or index >= len(rows) or rows[index][2]:
            return
        name = rows[index][0]
        answer = QMessageBox.question(
            self,
            "Borrar plantilla",
            f"¿Borrar «{name}»?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        prompts = list(self.settings.prompts)
        del prompts[index]
        self.settings.prompts = prompts
        self._save()
        self.notice.setText("")
        self._fill(min(index, len(prompts)))

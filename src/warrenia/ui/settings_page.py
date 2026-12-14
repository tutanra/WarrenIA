"""Apartado de configuración: elección del tema."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from warrenia.ui.theme import THEMES, Palette


class SettingsPage(QWidget):
    chosen = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("page")
        self._cards: dict[str, _ThemeCard] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        title = QLabel("Apariencia")
        title.setObjectName("phaseTitle")
        hint = QLabel("Elige un tema. El cambio se aplica al momento y se recuerda al volver a abrir el programa.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(hint)
        for kind, heading in (("Oscuro", "Temas oscuros"), ("Claro", "Temas claros")):
            layout.addWidget(self._section(heading, [theme for theme in THEMES if theme.kind == kind]))
        layout.addStretch(1)

    def set_current(self, theme_id: str) -> None:
        for card_id, card in self._cards.items():
            card.set_selected(card_id == theme_id)

    def _section(self, heading: str, themes: list[Palette]) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        label = QLabel(heading)
        label.setObjectName("muted")
        layout.addWidget(label)
        grid = QGridLayout()
        grid.setSpacing(12)
        for index, theme in enumerate(themes):
            card = _ThemeCard(theme)
            card.clicked.connect(self.chosen.emit)
            self._cards[theme.id] = card
            grid.addWidget(card, index // 4, index % 4)
        layout.addLayout(grid)
        return block


class _ThemeCard(QFrame):
    clicked = pyqtSignal(str)

    def __init__(self, theme: Palette) -> None:
        super().__init__()
        self.theme_id = theme.id
        self.setObjectName("themeCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(148, 84)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        swatches = QHBoxLayout()
        swatches.setSpacing(6)
        for color in (theme.window, theme.accent, theme.gain):
            chip = QFrame()
            chip.setFixedSize(18, 18)
            chip.setStyleSheet(f"background: {color}; border: 1px solid {theme.line}; border-radius: 4px;")
            swatches.addWidget(chip)
        swatches.addStretch(1)
        name = QLabel(theme.name)
        name.setObjectName("phaseTitle")
        kind = QLabel(theme.kind)
        kind.setObjectName("muted")
        layout.addLayout(swatches)
        layout.addWidget(name)
        layout.addWidget(kind)
        for child in self.findChildren(QWidget):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.theme_id)
        super().mousePressEvent(event)

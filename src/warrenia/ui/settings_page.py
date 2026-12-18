"""Apartado de configuración: tema y escala de la interfaz."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget

from warrenia.ui.theme import THEMES, Palette, px


class SettingsPage(QWidget):
    chosen = pyqtSignal(str)
    scaled = pyqtSignal(float)
    export_requested = pyqtSignal()
    import_requested = pyqtSignal()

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
        layout.addWidget(self._scale_section())
        layout.addWidget(self._simulation_section())
        layout.addStretch(1)

    def set_current(self, theme_id: str) -> None:
        for card_id, card in self._cards.items():
            card.set_selected(card_id == theme_id)

    def set_scale(self, scale: float) -> None:
        percent = round(scale * 100)
        self.scale_slider.blockSignals(True)
        self.scale_slider.setValue(percent)
        self.scale_slider.blockSignals(False)
        self.scale_value.setText(f"{percent} %")

    def apply_scale(self) -> None:
        for card in self._cards.values():
            card.apply_scale()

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

    def _scale_section(self) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(8)
        title = QLabel("Tamaño")
        title.setObjectName("phaseTitle")
        hint = QLabel("Escala la interfaz. El cambio se aplica al momento y se recuerda al volver a abrir el programa.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.scale_slider = QSlider(Qt.Orientation.Horizontal)
        self.scale_slider.setRange(80, 150)
        self.scale_slider.setSingleStep(10)
        self.scale_slider.setPageStep(10)
        self.scale_slider.setTickInterval(10)
        self.scale_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.scale_slider.setValue(100)
        self.scale_value = QLabel("100 %")
        self.scale_value.setMinimumWidth(52)
        self.scale_slider.valueChanged.connect(self._on_scale)
        row.addWidget(self.scale_slider, 1)
        row.addWidget(self.scale_value)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addLayout(row)
        return block

    def _on_scale(self, value: int) -> None:
        snapped = int(round(value / 10) * 10)
        snapped = min(150, max(80, snapped))
        if snapped != value:
            self.scale_slider.setValue(snapped)
            return
        self.scale_value.setText(f"{snapped} %")
        self.scaled.emit(snapped / 100)

    def _simulation_section(self) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(8)
        title = QLabel("Simulación")
        title.setObjectName("phaseTitle")
        hint = QLabel(
            "Exporta las compras a un archivo JSON o recupéralas. La importación sustituye la simulación actual."
        )
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        row = QHBoxLayout()
        row.setSpacing(8)
        export_button = QPushButton("Exportar")
        export_button.clicked.connect(self.export_requested.emit)
        import_button = QPushButton("Importar")
        import_button.clicked.connect(self.import_requested.emit)
        row.addWidget(export_button)
        row.addWidget(import_button)
        row.addStretch(1)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addLayout(row)
        return block


class _ThemeCard(QFrame):
    clicked = pyqtSignal(str)

    def __init__(self, theme: Palette) -> None:
        super().__init__()
        self.theme_id = theme.id
        self._swatches: list[tuple[QFrame, str, str]] = []
        self.setObjectName("themeCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        swatches = QHBoxLayout()
        swatches.setSpacing(6)
        for color in (theme.window, theme.accent, theme.gain):
            chip = QFrame()
            chip.setStyleSheet(f"background: {color}; border: 1px solid {theme.line}; border-radius: 4px;")
            self._swatches.append((chip, color, theme.line))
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
        self.apply_scale()

    def apply_scale(self) -> None:
        self.setMinimumSize(px(148), px(84))
        for chip, color, line in self._swatches:
            chip.setFixedSize(px(18), px(18))
            chip.setStyleSheet(
                f"background: {color}; border: {px(1)}px solid {line}; border-radius: {px(4)}px;"
            )

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.theme_id)
        super().mousePressEvent(event)

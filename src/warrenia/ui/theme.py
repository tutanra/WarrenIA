"""Temas de la ventana. El aspecto activo se aplica con una hoja de estilo."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    id: str
    name: str
    kind: str
    window: str
    card: str
    raised: str
    text: str
    muted: str
    line: str
    accent: str
    accent_hover: str
    accent_soft: str
    accent_text: str
    gain: str
    loss: str
    gain_soft: str
    loss_soft: str
    input: str
    selection: str
    selection_text: str
    earnings_bg: str
    earnings_fg: str
    disabled: str
    guide: str
    flat: str


def _dark(**kwargs: str) -> Palette:
    return Palette(kind="Oscuro", **kwargs)  # type: ignore[arg-type]


def _light(**kwargs: str) -> Palette:
    return Palette(kind="Claro", **kwargs)  # type: ignore[arg-type]


THEMES: tuple[Palette, ...] = (
    _dark(
        id="grafito",
        name="Grafito",
        window="#1C1F24",
        card="#22262C",
        raised="#262A31",
        text="#E8E6E3",
        muted="#A7A29A",
        line="#343A44",
        accent="#3D8B6E",
        accent_hover="#4EA384",
        accent_soft="#24382F",
        accent_text="#F4F7F4",
        gain="#8FCBB3",
        loss="#E0A090",
        gain_soft="#1C2823",
        loss_soft="#2A2220",
        input="#1C1F24",
        selection="#2C4A3E",
        selection_text="#F4F1EA",
        earnings_bg="#3A3324",
        earnings_fg="#F3E6C4",
        disabled="#6E6A64",
        guide="#6E7A74",
        flat="#3A414B",
    ),
    _dark(
        id="medianoche",
        name="Medianoche",
        window="#1E1E1E",
        card="#252526",
        raised="#2D2D30",
        text="#D4D4D4",
        muted="#9D9D9D",
        line="#3C3C3C",
        accent="#007ACC",
        accent_hover="#1C8AD6",
        accent_soft="#04395E",
        accent_text="#FFFFFF",
        gain="#6FCF97",
        loss="#F08A7A",
        gain_soft="#1A2A22",
        loss_soft="#2A1E1C",
        input="#1E1E1E",
        selection="#094771",
        selection_text="#FFFFFF",
        earnings_bg="#3A3424",
        earnings_fg="#F3E6C4",
        disabled="#6E6E6E",
        guide="#6E6E6E",
        flat="#3C3C3C",
    ),
    _dark(
        id="nord",
        name="Nord",
        window="#2E3440",
        card="#3B4252",
        raised="#434C5E",
        text="#ECEFF4",
        muted="#A7B1C2",
        line="#4C566A",
        accent="#88C0D0",
        accent_hover="#8FBCBB",
        accent_soft="#3B4A54",
        accent_text="#2E3440",
        gain="#A3BE8C",
        loss="#BF616A",
        gain_soft="#333C3A",
        loss_soft="#3C3438",
        input="#2E3440",
        selection="#434C5E",
        selection_text="#ECEFF4",
        earnings_bg="#433E34",
        earnings_fg="#EBCB8B",
        disabled="#6B7384",
        guide="#7B88A1",
        flat="#4C566A",
    ),
    _dark(
        id="dracula",
        name="Drácula",
        window="#282A36",
        card="#343746",
        raised="#44475A",
        text="#F8F8F2",
        muted="#9A9CB3",
        line="#44475A",
        accent="#BD93F9",
        accent_hover="#CBA6FC",
        accent_soft="#3D3456",
        accent_text="#282A36",
        gain="#69E3A0",
        loss="#FF8B8B",
        gain_soft="#24362E",
        loss_soft="#3A2A32",
        input="#282A36",
        selection="#44475A",
        selection_text="#F8F8F2",
        earnings_bg="#3E3A2A",
        earnings_fg="#F1FA8C",
        disabled="#6272A4",
        guide="#6272A4",
        flat="#44475A",
    ),
    _light(
        id="papel",
        name="Papel",
        window="#F6F8FA",
        card="#FFFFFF",
        raised="#F0F3F6",
        text="#1F2328",
        muted="#656D76",
        line="#D0D7DE",
        accent="#0969DA",
        accent_hover="#0860C7",
        accent_soft="#DDF4FF",
        accent_text="#FFFFFF",
        gain="#1A7F37",
        loss="#CF222E",
        gain_soft="#DAFBE1",
        loss_soft="#FFEBE9",
        input="#FFFFFF",
        selection="#B6E3FF",
        selection_text="#1F2328",
        earnings_bg="#FFF8C5",
        earnings_fg="#6F4E00",
        disabled="#8C959F",
        guide="#8C959F",
        flat="#D0D7DE",
    ),
    _light(
        id="nieve",
        name="Nieve",
        window="#F4F7FB",
        card="#FFFFFF",
        raised="#E8EEF6",
        text="#1B2430",
        muted="#5E6B7A",
        line="#D5DEE9",
        accent="#2563EB",
        accent_hover="#1D4ED8",
        accent_soft="#DBEAFE",
        accent_text="#FFFFFF",
        gain="#15803D",
        loss="#B91C1C",
        gain_soft="#DCFCE7",
        loss_soft="#FEE2E2",
        input="#FFFFFF",
        selection="#DBEAFE",
        selection_text="#1B2430",
        earnings_bg="#FEF3C7",
        earnings_fg="#92400E",
        disabled="#94A3B8",
        guide="#94A3B8",
        flat="#D5DEE9",
    ),
    _light(
        id="solar",
        name="Solar",
        window="#FDF6E3",
        card="#FFFBF0",
        raised="#EEE8D5",
        text="#586E75",
        muted="#839496",
        line="#D6CDB8",
        accent="#268BD2",
        accent_hover="#1A7BB8",
        accent_soft="#E4E0C8",
        accent_text="#FDF6E3",
        gain="#859900",
        loss="#DC322F",
        gain_soft="#E7E8C8",
        loss_soft="#F6D6D0",
        input="#FFFBF0",
        selection="#EEE8D5",
        selection_text="#586E75",
        earnings_bg="#F7E7C2",
        earnings_fg="#6C5840",
        disabled="#93A1A1",
        guide="#93A1A1",
        flat="#D6CDB8",
    ),
    _light(
        id="lino",
        name="Lino",
        window="#F7F4EF",
        card="#FFFCF8",
        raised="#EFEAE3",
        text="#2C2825",
        muted="#6F675F",
        line="#E0D8CE",
        accent="#2F7D57",
        accent_hover="#27694A",
        accent_soft="#E5F2EB",
        accent_text="#F7F4EF",
        gain="#1F7A4D",
        loss="#B42318",
        gain_soft="#E5F2EB",
        loss_soft="#F8E4E1",
        input="#FFFCF8",
        selection="#E5F2EB",
        selection_text="#2C2825",
        earnings_bg="#F6E7C1",
        earnings_fg="#6F4E00",
        disabled="#A3988C",
        guide="#A3988C",
        flat="#E0D8CE",
    ),
)

_COLOR_FIELDS = (
    "window",
    "card",
    "raised",
    "text",
    "muted",
    "line",
    "accent",
    "accent_hover",
    "accent_soft",
    "accent_text",
    "gain",
    "loss",
    "gain_soft",
    "loss_soft",
    "input",
    "selection",
    "selection_text",
    "earnings_bg",
    "earnings_fg",
    "disabled",
    "guide",
    "flat",
)

_current: Palette | None = None
_scale = 1.0
_MIN_SCALE = 0.8
_MAX_SCALE = 1.5
_PX = re.compile(r"(\d+(?:\.\d+)?)px")


def theme_by_id(theme_id: str) -> Palette:
    for theme in THEMES:
        if theme.id == theme_id:
            return theme
    return THEMES[0]


def use_palette(palette: Palette) -> None:
    global _current
    _current = palette


def current_palette() -> Palette:
    return _current if _current is not None else THEMES[0]


def ui_scale() -> float:
    return _scale


def normalize_scale(value: object) -> float:
    """Escala entre 80 % y 150 %. Cualquier otro valor vuelve al 100 %."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 1.0
    number = float(value)
    if number != number or number < _MIN_SCALE or number > _MAX_SCALE:
        return 1.0
    return number


def use_scale(value: float) -> None:
    global _scale
    _scale = normalize_scale(value)


def px(value: float) -> int:
    """Píxeles según la escala de la interfaz. Un píxel no baja de 1."""
    return max(1, round(float(value) * _scale))


def stylesheet(palette: Palette) -> str:
    css = _TEMPLATE
    for key in sorted(_COLOR_FIELDS, key=len, reverse=True):
        css = css.replace("{" + key + "}", getattr(palette, key))
    return _PX.sub(lambda match: f"{px(float(match.group(1)))}px", css)


_TEMPLATE = """
QWidget {
    color: {text};
    font-family: "Segoe UI";
    font-size: 13px;
}
QMainWindow, QWidget#root {
    background: {window};
}
QFrame#header {
    background: {window};
    border: none;
}
QFrame#criteria, QFrame#clockStrip {
    background: {card};
    border: 1px solid {line};
    border-radius: 10px;
}
QFrame#phaseCard {
    background: {raised};
    border: 1px solid {line};
    border-radius: 10px;
}
QFrame#phaseCard[phase="running"] {
    border-color: {accent};
}
QFrame#phaseCard[phase="done"] {
    border-color: {accent};
}
QFrame#phaseCard[phase="error"] {
    border-color: {loss};
}
QFrame#logCard, QFrame#tableCard, QFrame#promptCard, QFrame#courseCard, QFrame#detailCard, QFrame#themeCard {
    background: {card};
    border: 1px solid {line};
    border-radius: 10px;
}
QFrame#courseCard[tone="gain"] {
    background: {gain_soft};
}
QFrame#courseCard[tone="loss"] {
    background: {loss_soft};
}
QFrame#courseCard[selected="true"], QFrame#themeCard[selected="true"] {
    border: 2px solid {accent};
}
QFrame#overviewCard {
    background: transparent;
    border: 1px solid {line};
    border-radius: 8px;
}
QFrame#overviewCard[selected="true"] {
    border: 2px solid {accent};
}
QLabel#title {
    font-size: 18px;
    font-weight: 600;
    background: transparent;
}
QLabel#subtitle, QLabel#muted, QLabel#phaseDetail, QLabel#phaseTime {
    color: {muted};
    background: transparent;
}
QLabel#phaseTitle {
    font-weight: 600;
    background: transparent;
}
QLabel#phaseStatus[phase="running"] { color: {gain}; background: transparent; }
QLabel#phaseStatus[phase="done"] { color: {gain}; background: transparent; }
QLabel#phaseStatus[phase="error"] { color: {loss}; background: transparent; }
QLabel#phaseStatus[phase="pending"] { color: {muted}; background: transparent; }
QLabel#phaseCounts {
    font-size: 15px;
    font-weight: 600;
    background: transparent;
}
QPlainTextEdit {
    background: {window};
    border: none;
    color: {text};
    font-family: Consolas, "Cascadia Mono", monospace;
    font-size: 12px;
}
QListWidget {
    background: {window};
    border: none;
    color: {text};
    outline: none;
}
QListWidget::item {
    padding: 4px 2px;
}
QListWidget::item:selected {
    background: {selection};
    color: {selection_text};
}
QProgressBar {
    background: {window};
    border: none;
    border-radius: 4px;
    height: 8px;
    text-align: center;
    color: transparent;
}
QProgressBar::chunk {
    background: {accent};
    border-radius: 4px;
}
QPushButton {
    background: transparent;
    border: 1px solid {line};
    border-radius: 8px;
    padding: 6px 12px;
    font-weight: 600;
    color: {text};
}
QPushButton:hover {
    border-color: {accent};
}
QPushButton:disabled {
    color: {disabled};
    border-color: {line};
}
QPushButton#chip {
    padding: 3px 8px;
    border-radius: 6px;
}
QPushButton#chip:checked {
    background: {accent};
    border: none;
    color: {accent_text};
}
QPushButton#chip:checked:hover {
    background: {accent_hover};
}
QPushButton#chip:disabled {
    color: {disabled};
    background: transparent;
    border: 1px solid {line};
}
QPushButton#primary {
    background: {accent};
    border: none;
    color: {accent_text};
}
QPushButton#primary:hover {
    background: {accent_hover};
}
QPushButton#primary:disabled {
    background: {raised};
    color: {muted};
}
QPushButton#nav {
    padding: 4px 8px;
}
QPushButton#nav[active="true"] {
    background: {accent_soft};
    border-color: {accent};
    color: {text};
}
QPushButton#icon {
    padding: 6px;
    min-width: 36px;
    max-width: 36px;
}
QPushButton#chartFit {
    background: transparent;
    border: none;
    border-radius: 4px;
    padding: 0;
    min-width: 0;
    max-width: none;
    font-weight: 400;
}
QPushButton#chartFit:hover {
    background: {accent_soft};
    border: none;
}
QLineEdit, QDateEdit, QTimeEdit, QDoubleSpinBox, QComboBox {
    background: {input};
    border: 1px solid {line};
    border-radius: 6px;
    padding: 4px 8px;
    color: {text};
    min-height: 24px;
}
QComboBox:hover {
    border-color: {accent};
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox QAbstractItemView {
    background: {card};
    color: {text};
    selection-background-color: {selection};
    selection-color: {selection_text};
    outline: none;
    border: 1px solid {line};
}
QDialog, QMessageBox, QInputDialog {
    background: {window};
    color: {text};
}
QDialog QLabel, QMessageBox QLabel, QInputDialog QLabel {
    color: {text};
    background: transparent;
}
QStackedWidget#pages, QWidget#page {
    background: {window};
}
QCheckBox {
    spacing: 8px;
    background: transparent;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid {guide};
    border-radius: 4px;
    background: {input};
}
QCheckBox::indicator:checked {
    background: {accent};
    border-color: {accent};
}
QTableWidget {
    background: {window};
    alternate-background-color: {card};
    gridline-color: {line};
    border: none;
    selection-background-color: {selection};
    selection-color: {selection_text};
}
QHeaderView::section {
    background: {raised};
    color: {muted};
    border: none;
    border-bottom: 1px solid {line};
    padding: 8px 6px;
    font-weight: 600;
}
QScrollBar:vertical, QScrollBar:horizontal {
    background: {window};
    border: none;
    margin: 0;
}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {
    background: {flat};
    border-radius: 4px;
    min-height: 24px;
    min-width: 24px;
}
QScrollBar::add-line, QScrollBar::sub-line {
    width: 0;
    height: 0;
}
QSplitter::handle {
    background: {window};
}
QScrollArea, QScrollArea > QWidget > QWidget {
    background: transparent;
    border: none;
}
QCalendarWidget QWidget {
    background: {card};
    color: {text};
}
QCalendarWidget QAbstractItemView:enabled {
    background: {card};
    color: {text};
    selection-background-color: {accent};
    selection-color: {accent_text};
}
"""

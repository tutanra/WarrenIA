"""Aspecto de la ventana."""

STYLESHEET = """
QWidget {
    color: #E8E6E3;
    font-family: "Segoe UI";
    font-size: 13px;
}
QMainWindow, QWidget#root {
    background: #1C1F24;
}
QFrame#header {
    background: #1C1F24;
    border-bottom: 1px solid #343A44;
}
QFrame#criteria {
    background: #22262C;
    border: 1px solid #343A44;
    border-radius: 10px;
}
QFrame#phaseCard {
    background: #262A31;
    border: 1px solid #343A44;
    border-radius: 10px;
}
QFrame#phaseCard[phase="running"] {
    border-color: #3D8B6E;
}
QFrame#phaseCard[phase="done"] {
    border-color: #2C5A48;
}
QFrame#phaseCard[phase="error"] {
    border-color: #C46B5A;
}
QFrame#logCard, QFrame#tableCard {
    background: #22262C;
    border: 1px solid #343A44;
    border-radius: 10px;
}
QLabel#title {
    font-size: 22px;
    font-weight: 600;
    background: transparent;
}
QLabel#subtitle, QLabel#muted, QLabel#phaseDetail, QLabel#phaseTime {
    color: #A7A29A;
    background: transparent;
}
QLabel#phaseTitle {
    font-weight: 600;
    background: transparent;
}
QLabel#phaseStatus[phase="running"] { color: #8FCBB3; background: transparent; }
QLabel#phaseStatus[phase="done"] { color: #8FCBB3; background: transparent; }
QLabel#phaseStatus[phase="error"] { color: #E0A090; background: transparent; }
QLabel#phaseStatus[phase="pending"] { color: #A7A29A; background: transparent; }
QLabel#phaseCounts {
    font-size: 15px;
    font-weight: 600;
    background: transparent;
}
QPlainTextEdit {
    background: #1C1F24;
    border: none;
    color: #D9D4CC;
    font-family: Consolas, "Cascadia Mono", monospace;
    font-size: 12px;
}
QProgressBar {
    background: #1C1F24;
    border: none;
    border-radius: 4px;
    height: 8px;
    text-align: center;
    color: transparent;
}
QProgressBar::chunk {
    background: #3D8B6E;
    border-radius: 4px;
}
QPushButton {
    background: transparent;
    border: 1px solid #4A5560;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 600;
}
QPushButton:hover {
    border-color: #8FCBB3;
    color: #F4F1EA;
}
QPushButton:disabled {
    color: #6E6A64;
    border-color: #343A44;
}
QPushButton#primary {
    background: #3D8B6E;
    border: none;
    color: #F4F7F4;
}
QPushButton#primary:hover {
    background: #4EA384;
}
QPushButton#primary:disabled {
    background: #2A3A34;
    color: #8A918C;
}
QPushButton#nav[active="true"] {
    background: #24382F;
    border-color: #3D8B6E;
    color: #F4F7F4;
}
QPushButton#icon {
    padding: 6px;
    min-width: 36px;
    max-width: 36px;
}
QLineEdit {
    background: #1C1F24;
    border: 1px solid #3A414B;
    border-radius: 6px;
    padding: 6px 8px;
}
QStackedWidget#pages, QWidget#page {
    background: #1C1F24;
}
QCheckBox {
    spacing: 8px;
    background: transparent;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid #6E7A74;
    border-radius: 4px;
    background: #1C1F24;
}
QCheckBox::indicator:checked {
    background: #3D8B6E;
    border-color: #3D8B6E;
}
QDoubleSpinBox {
    background: #1C1F24;
    border: 1px solid #3A414B;
    border-radius: 6px;
    padding: 4px 8px;
    min-width: 120px;
}
QTableWidget {
    background: #1C1F24;
    alternate-background-color: #22262C;
    gridline-color: #2E343D;
    border: none;
    selection-background-color: #2C4A3E;
    selection-color: #F4F1EA;
}
QHeaderView::section {
    background: #262A31;
    color: #A7A29A;
    border: none;
    border-bottom: 1px solid #343A44;
    padding: 8px 6px;
    font-weight: 600;
}
QScrollBar:vertical, QScrollBar:horizontal {
    background: #1C1F24;
    border: none;
    margin: 0;
}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {
    background: #3A414B;
    border-radius: 4px;
    min-height: 24px;
    min-width: 24px;
}
QScrollBar::add-line, QScrollBar::sub-line {
    width: 0;
    height: 0;
}
QSplitter::handle {
    background: #1C1F24;
}
QScrollArea, QScrollArea > QWidget > QWidget {
    background: transparent;
    border: none;
}
"""

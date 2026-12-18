"""Ventana de WarrenIA: fases, progreso y hoja de cierre."""

from __future__ import annotations

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QColor
from pathlib import Path

from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from warrenia.data.provider import NasdaqYahooProvider
from warrenia.domain.models import (
    PHASE_LABELS,
    PHASE_ORDER,
    LogUpdate,
    PhaseId,
    PhaseUpdate,
    ProgressUpdate,
    RowsUpdate,
    ScreenCriteria,
    ScreenResult,
    ScreenRow,
)
from warrenia.export.writers import write_sheet
from warrenia.dashboard.store import load_market_book
from warrenia.paths import cache_dir, export_dir
from warrenia.pipeline.screen import ScreenPipeline
from warrenia.ui.formatters import money, points, price, session_label, shares
from warrenia.ui.dashboard_page import DashboardPage
from warrenia.ui.icons import app_icon, refresh_icon
from warrenia.ui.market_worker import MarketWorker
from warrenia.ui.prompt_column import PromptColumn
from warrenia.ui.settings_page import SettingsPage
from warrenia.ui.settings_store import Settings, load_settings, save_settings
from warrenia.ui.simulation_page import SimulationPage
from warrenia.ui.theme import current_palette, px, stylesheet, theme_by_id, ui_scale, use_palette, use_scale
from warrenia.ui.updater import UpdateController
from warrenia import __version__

HEADERS = (
    "Símbolo",
    "Nombre",
    "Mercado",
    "Sesión",
    "Cierre",
    "SMA 20",
    "SMA 50",
    "SMA 200",
    "RSI 14",
    "RSI 2",
    "MACD",
    "Señal",
    "Histograma",
    "ATR 14",
    "Rango %",
    "Volumen",
    "Vol. medio",
    "Vol. medio USD",
    "RVol",
    "Capitalización",
    "Resultados",
    "Fecha",
    "Momento",
)


class _CompactSpin(QDoubleSpinBox):
    def minimumSizeHint(self):  # noqa: N802
        size = super().minimumSizeHint()
        size.setWidth(112)
        return size

    def sizeHint(self):  # noqa: N802
        size = super().sizeHint()
        size.setWidth(120)
        return size


class NumberItem(QTableWidgetItem):
    def __init__(self, text: str, value: float) -> None:
        super().__init__(text)
        self.setData(Qt.ItemDataRole.UserRole, value)
        self.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def __lt__(self, other: QTableWidgetItem) -> bool:
        left = self.data(Qt.ItemDataRole.UserRole)
        right = other.data(Qt.ItemDataRole.UserRole)
        try:
            return float(left) < float(right)
        except (TypeError, ValueError):
            return str(left) < str(right)


class PhaseCard(QFrame):
    def __init__(self, phase: PhaseId) -> None:
        super().__init__()
        self.phase = phase
        self.setObjectName("phaseCard")
        self.setProperty("phase", "pending")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(2)
        top = QHBoxLayout()
        title = QLabel(PHASE_LABELS[phase])
        title.setObjectName("phaseTitle")
        self.status = QLabel("Pendiente")
        self.status.setObjectName("phaseStatus")
        self.status.setProperty("phase", "pending")
        top.addWidget(title)
        top.addStretch(1)
        top.addWidget(self.status)
        self.summary = QLabel("—")
        self.summary.setObjectName("phaseDetail")
        self.summary.setWordWrap(True)
        layout.addLayout(top)
        layout.addWidget(self.summary)

    def apply(self, update: PhaseUpdate) -> None:
        labels = {
            "pending": "Pendiente",
            "running": "En curso",
            "done": "Listo",
            "error": "Error",
        }
        self.setProperty("phase", update.status)
        self.status.setProperty("phase", update.status)
        self.status.setText(labels.get(update.status, update.status))
        self._refresh(self)
        self._refresh(self.status)
        if update.status == "pending":
            self.summary.setText("—")
            return
        parts: list[str] = []
        if update.entered is not None and update.kept is not None:
            parts.append(f"{update.entered:,} → {update.kept:,}")
        elif update.entered is not None:
            parts.append(f"{update.entered:,}")
        if update.detail:
            parts.append(update.detail)
        if update.elapsed_s is not None:
            parts.append(f"{update.elapsed_s:.1f} s")
        self.summary.setText(" · ".join(parts) if parts else "—")

    @staticmethod
    def _refresh(widget: QWidget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)


class ScreenWorker(QThread):
    event_ready = pyqtSignal(object)
    succeeded = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, criteria: ScreenCriteria, destination: Path) -> None:
        super().__init__()
        self.criteria = criteria
        self.destination = destination

    def run(self) -> None:
        try:
            pipeline = ScreenPipeline(NasdaqYahooProvider(cache_dir()), self.destination)
            result = pipeline.run(self.criteria, on_event=self.event_ready.emit)
            self.succeeded.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("WarrenIA")
        self.setWindowIcon(app_icon())
        self.resize(1280, 840)
        self.setMinimumSize(740, 480)
        self.rows: list[ScreenRow] = []
        self.result: ScreenResult | None = None
        self._export_folder = export_dir()
        self._prompt_fitted = False
        self.worker: ScreenWorker | None = None
        self._market_worker: MarketWorker | None = None
        self._market_timer: QTimer | None = None
        self.book = None
        self.settings: Settings = load_settings()
        use_palette(theme_by_id(self.settings.theme))
        use_scale(self.settings.ui_scale)
        self._apply_stylesheet()

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setSpacing(12)
        outer.addWidget(self._build_header())
        self.stack = QStackedWidget()
        self.stack.setObjectName("pages")
        self.dashboard = DashboardPage()
        self.stack.addWidget(self.dashboard)
        self.stack.addWidget(self._build_export_page())
        self.simulation = SimulationPage()
        self.stack.addWidget(self.simulation)
        self.settings_page = SettingsPage()
        self.settings_page.set_current(current_palette().id)
        self.settings_page.set_scale(ui_scale())
        self.settings_page.chosen.connect(self._apply_theme)
        self.settings_page.scaled.connect(self._apply_scale)
        self.settings_page.export_requested.connect(self._export_simulation)
        self.settings_page.import_requested.connect(self._import_simulation)
        self.simulation.purchased.connect(self.refresh_market)
        self._refresh_pending = False
        self.stack.addWidget(self.settings_page)
        outer.addWidget(self.stack, 1)
        self.book = load_market_book()
        if self.book is not None:
            self.dashboard.set_book(self.book)
            self.simulation.apply_book(self.book)
        self._show_page("dashboard")
        self._append_log("Listo. El cierre es la última sesión ya cerrada en Nueva York.")
        self.updater = UpdateController(self)

    def _build_header(self) -> QWidget:
        frame = QFrame()
        frame.setObjectName("header")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(0, 0, 0, 4)
        layout.setSpacing(8)
        title = QLabel("WarrenIA")
        title.setObjectName("title")
        version = QLabel(__version__)
        version.setObjectName("subtitle")
        self.update_button = QPushButton("Actualizar")
        self.update_button.setObjectName("primary")
        self.update_button.setVisible(False)
        self.dashboard_nav = QPushButton("Dashboard")
        self.dashboard_nav.setObjectName("nav")
        self.dashboard_nav.clicked.connect(lambda: self._show_page("dashboard"))
        self.export_nav = QPushButton("Exportación")
        self.export_nav.setObjectName("nav")
        self.export_nav.clicked.connect(lambda: self._show_page("export"))
        self.simulation_nav = QPushButton("Simulación")
        self.simulation_nav.setObjectName("nav")
        self.simulation_nav.clicked.connect(lambda: self._show_page("simulation"))
        self.settings_nav = QPushButton("Configuración")
        self.settings_nav.setObjectName("nav")
        self.settings_nav.clicked.connect(lambda: self._show_page("settings"))
        self.session = QLabel(session_label(None))
        self.session.setObjectName("subtitle")
        self.session.setMinimumWidth(0)
        self.session.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        top = QHBoxLayout()
        top.addWidget(title)
        top.addWidget(version)
        top.addStretch(1)
        top.addWidget(self.session)
        nav = QHBoxLayout()
        nav.addWidget(self.dashboard_nav)
        nav.addWidget(self.export_nav)
        nav.addWidget(self.simulation_nav)
        nav.addStretch(1)
        nav.addWidget(self.update_button)
        nav.addWidget(self.settings_nav)
        layout.addLayout(top)
        layout.addLayout(nav)
        return frame

    def _build_criteria(self) -> QWidget:
        frame = QFrame()
        frame.setObjectName("criteria")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(8)
        self.dow_box = QCheckBox("Dow Jones")
        self.dow_box.setChecked(True)
        self.nasdaq_box = QCheckBox("Nasdaq")
        self.nasdaq_box.setChecked(True)
        layout.addWidget(self.dow_box)
        layout.addWidget(self.nasdaq_box)
        layout.addSpacing(8)
        layout.addWidget(self._field_label("Cap. mínima"))
        self.cap_input = self._spin(2000, 100, 5_000_000)
        self.cap_input.setToolTip("Capitalización mínima, en millones de dólares. El valor inicial equivale a 2.000 millones.")
        layout.addWidget(self.cap_input)
        unit = QLabel("mill. USD")
        unit.setObjectName("muted")
        layout.addWidget(unit)
        layout.addSpacing(8)
        layout.addWidget(self._field_label("Vol. medio"))
        self.volume_input = self._spin(1_000_000, 100_000, 100_000_000_000)
        self.volume_input.setToolTip("Dólares negociados de media en las últimas 20 sesiones.")
        layout.addWidget(self.volume_input)
        volume_unit = QLabel("USD")
        volume_unit.setObjectName("muted")
        layout.addWidget(volume_unit)
        layout.addStretch(1)
        self.refresh_button = QPushButton()
        self.refresh_button.setObjectName("icon")
        self.refresh_button.setIcon(refresh_icon(current_palette().text))
        self.refresh_button.setFixedSize(px(36), px(36))
        self.refresh_button.setToolTip("Actualizar el panel y los precios de la simulación")
        self.refresh_button.clicked.connect(self.refresh_market)
        self.run_button = QPushButton("Ejecutar")
        self.run_button.setObjectName("primary")
        self.run_button.clicked.connect(self._run)
        self.export_button = QPushButton("Exportar")
        self.export_button.setVisible(False)
        self.export_button.setToolTip("Elige una carpeta y guarda ahí el CSV y el Excel.")
        self.export_button.clicked.connect(self._export_again)
        layout.addWidget(self.refresh_button)
        layout.addWidget(self.run_button)
        layout.addWidget(self.export_button)
        return frame

    def _build_export_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("page")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(self._build_criteria())
        right = QSplitter(Qt.Orientation.Vertical)
        right.addWidget(self._build_log())
        right.addWidget(self._build_table_card())
        right.setStretchFactor(1, 1)
        right.setSizes([210, 520])
        right.setMinimumWidth(px(180))
        right.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        body = QSplitter(Qt.Orientation.Horizontal)
        body.addWidget(self._build_phases())
        body.addWidget(right)
        body.addWidget(self._build_prompts())
        body.setStretchFactor(0, 0)
        body.setStretchFactor(1, 1)
        body.setStretchFactor(2, 1)
        body.setSizes([260, 380, 640])
        self._export_split = body
        layout.addWidget(body, 1)
        return page

    def _build_prompts(self) -> QWidget:
        self.prompt_column = PromptColumn(self.settings, lambda: save_settings(self.settings))
        return self.prompt_column

    def _build_phases(self) -> QWidget:
        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.cards: dict[PhaseId, PhaseCard] = {}
        for phase in PHASE_ORDER:
            card = PhaseCard(phase)
            self.cards[phase] = card
            layout.addWidget(card)
        layout.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(column)
        scroll.setMinimumWidth(200)
        return scroll

    def _build_log(self) -> QWidget:
        card = QFrame()
        card.setObjectName("logCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        self.progress_label = QLabel("Sin ejecución")
        self.progress_label.setObjectName("subtitle")
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(400)
        layout.addWidget(self.progress_label)
        layout.addWidget(self.progress)
        layout.addWidget(self.log, 1)
        return card

    def _build_table_card(self) -> QWidget:
        card = QFrame()
        card.setObjectName("tableCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(8, 8, 8, 8)
        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(False)
        header.setSortIndicatorShown(False)
        header.sectionClicked.connect(self._toggle_sort)
        self._sort_direction: dict[int, Qt.SortOrder] = {}
        self.table.setColumnWidth(0, 84)
        self.table.setColumnWidth(1, 240)
        self.table.setColumnWidth(2, 150)
        for index in range(3, len(HEADERS)):
            self.table.setColumnWidth(index, 110)
        self.table.setMinimumWidth(0)
        self.table.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.table)
        return card

    def _run(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        criteria = self._criteria_from_form()
        if not criteria.include_dow and not criteria.include_nasdaq:
            self._append_log("Elige Dow Jones, Nasdaq o ambos.")
            return
        self.rows = []
        self.result = None
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        self.export_button.setVisible(False)
        self.session.setText(session_label(None))
        self.progress.setValue(0)
        self.progress_label.setText("Preparando el universo")
        for phase, card in self.cards.items():
            card.apply(PhaseUpdate(phase=phase, status="pending"))
        self._set_busy(True)
        self._append_log("Empieza el screener.")
        self.worker = ScreenWorker(criteria, export_dir())
        self.worker.event_ready.connect(self._on_event)
        self.worker.succeeded.connect(self._on_success)
        self.worker.failed.connect(self._on_failure)
        self.worker.finished.connect(self._set_idle)
        self.worker.start()

    def _on_event(self, event: object) -> None:
        if isinstance(event, PhaseUpdate):
            self.cards[event.phase].apply(event)
            return
        if isinstance(event, ProgressUpdate):
            if event.total <= 0:
                self.progress.setValue(0)
            else:
                self.progress.setValue(int(event.completed / event.total * 100))
            self.progress_label.setText(event.detail or "Descargando histórico")
            return
        if isinstance(event, LogUpdate):
            self._append_log(event.message)
            return
        if isinstance(event, RowsUpdate):
            if event.replace:
                self.rows = list(event.rows)
                self._fill_table(self.rows)
            else:
                self.rows.extend(event.rows)
                self._append_rows(event.rows)

    def _on_success(self, result: object) -> None:
        if not isinstance(result, ScreenResult):
            return
        self.result = result
        self.rows = list(result.rows)
        self.session.setText(session_label(result.session_date))
        self.progress.setValue(100)
        self.progress_label.setText(f"{len(result.rows)} valores en la hoja")
        self.export_button.setVisible(bool(result.rows))

    def _on_failure(self, _message: str) -> None:
        self.progress_label.setText("Interrumpido")

    def _toggle_sort(self, column: int) -> None:
        previous = self._sort_direction.get(column)
        order = (
            Qt.SortOrder.DescendingOrder
            if previous == Qt.SortOrder.AscendingOrder
            else Qt.SortOrder.AscendingOrder
        )
        self._sort_direction = {column: order}
        self.table.sortItems(column, order)
        header = self.table.horizontalHeader()
        header.setSortIndicator(column, order)
        header.setSortIndicatorShown(True)

    def _export_again(self) -> None:
        if self.result is None or self.result.session_date is None:
            return
        folder = QFileDialog.getExistingDirectory(self, "Destino de la hoja", str(self._export_folder))
        if not folder:
            return
        destination = Path(folder)
        destination.mkdir(parents=True, exist_ok=True)
        self._export_folder = destination
        csv_path, xlsx_path = write_sheet(self.rows, destination, self.result.session_date)
        self._append_log(f"Exportación actualizada en {destination}: {csv_path.name} y {xlsx_path.name}")

    def _criteria_from_form(self) -> ScreenCriteria:
        return ScreenCriteria(
            include_dow=self.dow_box.isChecked(),
            include_nasdaq=self.nasdaq_box.isChecked(),
            min_market_cap=float(self.cap_input.value()) * 1_000_000,
            min_avg_dollar_volume=float(self.volume_input.value()),
        )

    def _set_busy(self, busy: bool) -> None:
        self.run_button.setEnabled(not busy)
        self.run_button.setText("Ejecutando…" if busy else "Ejecutar")
        self.dow_box.setEnabled(not busy)
        self.nasdaq_box.setEnabled(not busy)
        self.cap_input.setEnabled(not busy)
        self.volume_input.setEnabled(not busy)
        if busy:
            self.export_button.setVisible(False)

    def _show_page(self, name: str) -> None:
        pages = {"dashboard": 0, "export": 1, "simulation": 2, "settings": 3}
        self.stack.setCurrentIndex(pages[name])
        buttons = {
            "dashboard": self.dashboard_nav,
            "export": self.export_nav,
            "simulation": self.simulation_nav,
            "settings": self.settings_nav,
        }
        for key, button in buttons.items():
            button.setProperty("active", key == name)
            button.style().unpolish(button)
            button.style().polish(button)
        if name == "export":
            QTimer.singleShot(0, self._fit_prompt_column)

    def begin_market_updates(self) -> None:
        if self._market_timer is not None:
            return
        self._market_timer = QTimer(self)
        self._market_timer.setInterval(5 * 60 * 1000)
        self._market_timer.timeout.connect(self.refresh_market)
        self._market_timer.start()
        self.refresh_market()
        self.updater.start()

    def _apply_stylesheet(self) -> None:
        sheet = stylesheet(current_palette())
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(sheet)
        self.setStyleSheet(sheet)

    def _export_simulation(self) -> None:
        path, _selected = QFileDialog.getSaveFileName(
            self,
            "Exportar simulación",
            str(self._export_folder / "simulacion.json"),
            "JSON (*.json)",
        )
        if not path:
            return
        destination = Path(path)
        if destination.suffix.lower() != ".json":
            destination = destination.with_suffix(".json")
        count = self.simulation.export_portfolio(destination)
        self._export_folder = destination.parent
        self._append_log(f"Simulación exportada ({count} compras): {destination}")

    def _import_simulation(self) -> None:
        path, _selected = QFileDialog.getOpenFileName(
            self,
            "Importar simulación",
            str(self._export_folder),
            "JSON (*.json)",
        )
        if not path:
            return
        if self.simulation.portfolio.positions:
            answer = QMessageBox.question(
                self,
                "Importar simulación",
                "Esto sustituye las compras actuales.",
                QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Ok:
                return
        try:
            count = self.simulation.import_portfolio(Path(path))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            QMessageBox.warning(self, "Importar simulación", "El archivo no es una simulación válida.")
            return
        self._append_log(f"Simulación importada ({count} compras): {path}")
        self.refresh_market()

    def _apply_theme(self, theme_id: str) -> None:
        palette = theme_by_id(theme_id)
        use_palette(palette)
        self._apply_stylesheet()
        self.settings.theme = palette.id
        save_settings(self.settings)
        self.settings_page.set_current(palette.id)
        self.refresh_button.setIcon(refresh_icon(palette.text))
        self.prompt_column.refresh_theme()
        self.dashboard.refresh_theme()
        self.simulation.refresh_theme()
        if self.rows:
            self._fill_table(self.rows)

    def _apply_scale(self, scale: float) -> None:
        use_scale(scale)
        self._apply_stylesheet()
        self.settings.ui_scale = ui_scale()
        save_settings(self.settings)
        self.refresh_button.setFixedSize(px(36), px(36))
        self.prompt_column.refresh_theme()
        self.settings_page.apply_scale()
        self.dashboard.refresh_theme()
        self.simulation.refresh_theme()
        if self.rows:
            self._fill_table(self.rows)

    def refresh_market(self) -> None:
        if self._market_worker is not None and self._market_worker.isRunning():
            self._refresh_pending = True
            return
        self._refresh_pending = False
        self.refresh_button.setEnabled(False)
        self.dashboard.set_status("Actualizando cotizaciones…")
        self._market_worker = MarketWorker(list(self.simulation.portfolio.positions), self.book)
        self._market_worker.preview.connect(self._on_market)
        self._market_worker.finished_ok.connect(self._on_market)
        self._market_worker.failed.connect(self._on_market_failed)
        self._market_worker.finished.connect(self._market_finished)
        self._market_worker.start()

    def _market_finished(self) -> None:
        self.refresh_button.setEnabled(True)
        if self._refresh_pending:
            self._refresh_pending = False
            QTimer.singleShot(0, self.refresh_market)

    def _on_market(self, book: object) -> None:
        from warrenia.dashboard.model import MarketBook

        if not isinstance(book, MarketBook):
            return
        self.book = book
        self.dashboard.set_book(book)
        self.simulation.apply_book(book)

    def _on_market_failed(self, message: str) -> None:
        self.dashboard.set_status(f"No se pudieron actualizar las cotizaciones: {message}")

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self._fit_prompt_column)

    def _fit_prompt_column(self) -> None:
        if self._prompt_fitted:
            return
        splitter = getattr(self, "_export_split", None)
        if splitter is None:
            return
        total = splitter.width()
        if total < 400:
            return
        handles = splitter.handleWidth() * max(splitter.count() - 1, 0)
        available = max(total - handles, 0)
        phases = splitter.widget(0)
        phase_width = max(phases.minimumWidth(), phases.sizeHint().width())
        phase_width = min(phase_width, int(available * 0.28))
        prompt_width = available // 2
        middle_width = available - phase_width - prompt_width
        if middle_width < px(180):
            middle_width = px(180)
            prompt_width = max(px(220), available - phase_width - middle_width)
        splitter.setSizes([phase_width, middle_width, prompt_width])
        self._prompt_fitted = True

    def _set_idle(self) -> None:
        self._set_busy(False)
        self.export_button.setVisible(self.result is not None and bool(self.rows))

    def _fill_table(self, rows: list[ScreenRow]) -> None:
        sorting = self.table.isSortingEnabled()
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        self._append_rows(rows)
        self.table.setSortingEnabled(sorting)

    def _append_rows(self, rows: list[ScreenRow]) -> None:
        if not rows:
            return
        start = self.table.rowCount()
        self.table.setRowCount(start + len(rows))
        for offset, row in enumerate(rows):
            for column, (text, value, numeric) in enumerate(self._cells(row)):
                item: QTableWidgetItem
                if numeric:
                    item = NumberItem(text, float(value))
                else:
                    item = QTableWidgetItem(text)
                    item.setData(Qt.ItemDataRole.UserRole, value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                palette = current_palette()
                if row.earnings_within_7d:
                    item.setBackground(QColor(palette.earnings_bg))
                    item.setForeground(QColor(palette.earnings_fg))
                else:
                    item.setForeground(QColor(palette.text))
                self.table.setItem(start + offset, column, item)

    def _append_log(self, message: str) -> None:
        from datetime import datetime

        stamp = datetime.now().strftime("%H:%M:%S")
        self.log.appendPlainText(f"{stamp}  {message}")

    @staticmethod
    def _cells(row: ScreenRow) -> list[tuple[str, object, bool]]:
        earnings = "Sí" if row.earnings_within_7d else "No"
        earnings_date = "—" if row.earnings_date is None else row.earnings_date.isoformat()
        return [
            (row.symbol, row.symbol, False),
            (row.name, row.name, False),
            (row.market, row.market, False),
            (row.session_date.isoformat(), row.session_date.isoformat(), False),
            (price(row.close), row.close, True),
            (price(row.sma_20), row.sma_20, True),
            (price(row.sma_50), row.sma_50, True),
            (price(row.sma_200), row.sma_200, True),
            (points(row.rsi_14), row.rsi_14, True),
            (points(row.rsi_2), row.rsi_2, True),
            (points(row.macd, 4), row.macd, True),
            (points(row.macd_signal, 4), row.macd_signal, True),
            (points(row.macd_histogram, 4), row.macd_histogram, True),
            (points(row.atr_14, 4), row.atr_14, True),
            (points(row.daily_range_pct), row.daily_range_pct, True),
            (shares(row.volume), row.volume, True),
            (shares(row.avg_volume_20), row.avg_volume_20, True),
            (money(row.avg_dollar_volume_20), row.avg_dollar_volume_20, True),
            (points(row.relative_volume), row.relative_volume, True),
            (money(row.market_cap), row.market_cap, True),
            (earnings, 1 if row.earnings_within_7d else 0, False),
            (earnings_date, earnings_date, False),
            (row.earnings_timing or "—", row.earnings_timing, False),
        ]

    @staticmethod
    def _field_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("muted")
        return label

    @staticmethod
    def _spin(value: float, step: float, maximum: float) -> QDoubleSpinBox:
        box = _CompactSpin()
        box.setRange(0, maximum)
        box.setDecimals(0)
        box.setSingleStep(step)
        box.setValue(value)
        box.setGroupSeparatorShown(True)
        box.setMinimumWidth(108)
        box.setMaximumWidth(132)
        return box

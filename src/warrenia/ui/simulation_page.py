"""Página de simulación: cada compra muestra su recorrido y, al pulsarla, el detalle."""

from __future__ import annotations

from datetime import datetime, timedelta

from PyQt6.QtCore import QDate, QSize, QTime, Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDateEdit,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from warrenia.dashboard.model import MarketBook, clean_company_name
from warrenia.data.yahoo import HistoryCache
from warrenia.domain.calendar import as_ny
from warrenia.paths import cache_dir, portfolio_path
from warrenia.simulation.candles import (
    INTERVALS,
    OVERVIEWS,
    RANGES,
    default_interval,
    load_candles,
    longest_allowed,
    overview_label,
    range_allowed,
    range_change,
)
from warrenia.simulation.course import position_course
from warrenia.simulation.market import download_purchase_quotes
from warrenia.simulation.orders import parse_orders
from warrenia.simulation.portfolio import Portfolio, Valuation, load_portfolio, save_portfolio
from warrenia.simulation.sheet import ImportedQuote
from warrenia.simulation.when import order_clock
from warrenia.ui.candle_chart import CandleChart
from warrenia.ui.icons import chart_fit_icon
from warrenia.ui.course_chart import CourseChart
from warrenia.ui.theme import current_palette, px


class _CompactAmount(QDoubleSpinBox):
    def minimumSizeHint(self):  # noqa: N802
        size = super().minimumSizeHint()
        size.setWidth(112)
        return size

    def sizeHint(self):  # noqa: N802
        size = super().sizeHint()
        size.setWidth(120)
        return size


class _CandleWorker(QThread):
    finished_ok = pyqtSignal(int, object, str, str)

    def __init__(
        self,
        token: int,
        symbol: str,
        interval: str,
        range_id: str,
        bought_at: datetime,
    ) -> None:
        super().__init__()
        self.token = token
        self.symbol = symbol
        self.interval = interval
        self.range_id = range_id
        self.bought_at = bought_at

    def run(self) -> None:
        try:
            frame, note = load_candles(self.symbol, self.interval, self.range_id, self.bought_at)
        except Exception:
            self.finished_ok.emit(self.token, None, "", "No se pudieron cargar las velas.")
            return
        self.finished_ok.emit(self.token, frame, note, "")


class _OverviewWorker(QThread):
    finished_ok = pyqtSignal(int, object)

    def __init__(self, token: int, symbol: str, bought_at: datetime | None) -> None:
        super().__init__()
        self.token = token
        self.symbol = symbol
        self.bought_at = bought_at

    def run(self) -> None:
        loaded: list[tuple[object, str]] = []
        for interval, range_id in OVERVIEWS:
            try:
                frame, _note = load_candles(self.symbol, interval, range_id, self.bought_at)
            except Exception:
                loaded.append((None, "No se pudieron cargar las velas."))
                continue
            loaded.append((frame, ""))
        self.finished_ok.emit(self.token, loaded)


class _QuoteWorker(QThread):
    finished_ok = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, symbols: list[str], moment: datetime) -> None:
        super().__init__()
        self.symbols = symbols
        self.moment = moment

    def run(self) -> None:
        try:
            self.finished_ok.emit(download_purchase_quotes(self.symbols, self.moment))
        except Exception as exc:
            self.failed.emit(str(exc))


class SimulationPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("page")
        self.portfolio = load_portfolio(portfolio_path())
        self._market_quotes: dict[str, ImportedQuote] = {}
        self._worker: _QuoteWorker | None = None
        self._orders: list[tuple[str, float]] = []
        self._bought_at: datetime | None = None
        self._rows: list[Valuation] = []
        self._cards: list[_CourseCard] = []
        self._selected: str | None = None
        self._interval = "1d"
        self._chart_range = "actual"
        self._chart_expanded = False
        self._candle_token = 0
        self._candle_key: tuple[str, str, str] | None = None
        self._candle_worker: _CandleWorker | None = None
        self._overview_token = 0
        self._overview_key: str | None = None
        self._overview_worker: _OverviewWorker | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(self._build_bar())
        self.note = QLabel(
            "Escribe los tickers, el día y la hora de la orden, y pulsa Comprar. "
            "El precio es el de esa hora; si el mercado estaba cerrado, el último cierre anterior. "
            "Pulsa una gráfica para abrirla en detalle."
        )
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.summary = QLabel("")
        self.summary.setObjectName("phaseTitle")
        layout.addWidget(self.summary)
        layout.addWidget(self._build_board(), 1)
        layout.addWidget(self._build_detail(), 1)
        self._show(self.portfolio.valuate({}))

    def _build_bar(self) -> QWidget:
        frame = QFrame()
        frame.setObjectName("criteria")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(8)
        top = QHBoxLayout()
        tickers_label = QLabel("Tickers")
        tickers_label.setObjectName("muted")
        self.tickers = QLineEdit()
        self.tickers.setPlaceholderText("AAPL o AAPL, MSFT o AAPL:1500, MSFT:800")
        amount_label = QLabel("Aportación")
        amount_label.setObjectName("muted")
        self.amount = _CompactAmount()
        self.amount.setRange(0, 100_000_000_000)
        self.amount.setDecimals(2)
        self.amount.setSingleStep(100)
        self.amount.setValue(1000)
        self.amount.setGroupSeparatorShown(True)
        self.amount.setToolTip("Importe en USD para cada ticker que no lleve su propia cifra.")
        unit = QLabel("USD")
        unit.setObjectName("muted")
        top.addWidget(tickers_label)
        top.addWidget(self.tickers, 1)
        self.use_purchase_amount = QCheckBox("Importe de la compra")
        self.use_purchase_amount.setToolTip(
            "Márcalo para usar este importe en la compra. Si no, se usa la aportación."
        )
        self.purchase_amount = _CompactAmount()
        self.purchase_amount.setRange(0, 100_000_000_000)
        self.purchase_amount.setDecimals(2)
        self.purchase_amount.setSingleStep(100)
        self.purchase_amount.setValue(1000)
        self.purchase_amount.setGroupSeparatorShown(True)
        self.purchase_amount.setVisible(False)
        self.purchase_amount.setToolTip("Importe de esta compra, en lugar de la aportación.")
        self.purchase_unit = QLabel("USD")
        self.purchase_unit.setObjectName("muted")
        self.purchase_unit.setVisible(False)
        self.use_purchase_amount.toggled.connect(self._toggle_purchase_amount)
        top.addWidget(amount_label)
        top.addWidget(self.amount)
        top.addWidget(unit)
        top.addWidget(self.use_purchase_amount)
        top.addWidget(self.purchase_amount)
        top.addWidget(self.purchase_unit)
        bottom = QHBoxLayout()
        day_label = QLabel("Día")
        day_label.setObjectName("muted")
        now = datetime.now().astimezone()
        self.buy_date = QDateEdit()
        self.buy_date.setCalendarPopup(True)
        self.buy_date.setDisplayFormat("dd/MM/yyyy")
        self.buy_date.setDate(QDate(now.year, now.month, now.day))
        self.buy_date.setMaximumDate(QDate(now.year, now.month, now.day))
        time_label = QLabel("Hora")
        time_label.setObjectName("muted")
        self.buy_time = QTimeEdit()
        self.buy_time.setDisplayFormat("HH:mm")
        self.buy_time.setTime(QTime(now.hour, now.minute))
        self.when_hint = QLabel("")
        self.when_hint.setObjectName("muted")
        self.when_hint.setMinimumWidth(0)
        self.when_hint.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.buy_date.dateChanged.connect(lambda _value: self._sync_hint())
        self.buy_time.timeChanged.connect(lambda _value: self._sync_hint())
        self._sync_hint()
        self.buy_button = QPushButton("Comprar")
        self.buy_button.setObjectName("primary")
        self.buy_button.clicked.connect(self._buy)
        bottom.addWidget(day_label)
        bottom.addWidget(self.buy_date)
        bottom.addWidget(time_label)
        bottom.addWidget(self.buy_time)
        bottom.addWidget(self.when_hint, 1)
        bottom.addWidget(self.buy_button)
        layout.addLayout(top)
        layout.addLayout(bottom)
        return frame

    def _build_board(self) -> QWidget:
        self.board_scroll = QScrollArea()
        self.board_scroll.setWidgetResizable(True)
        self.board_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.board = QWidget()
        self.board_layout = QGridLayout(self.board)
        self.board_layout.setContentsMargins(0, 0, 0, 0)
        self.board_layout.setSpacing(12)
        self.board_scroll.setWidget(self.board)
        return self.board_scroll

    def _build_detail(self) -> QWidget:
        self.detail = QFrame()
        self.detail.setObjectName("detailCard")
        layout = QVBoxLayout(self.detail)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)
        head = QHBoxLayout()
        self.back_button = QPushButton("Atrás")
        self.back_button.clicked.connect(self._close_detail)
        self.detail_title = QLabel("")
        self.detail_title.setObjectName("phaseTitle")
        self.detail_change = QLabel("")
        head.addWidget(self.back_button)
        head.addWidget(self.detail_title, 1)
        head.addWidget(self.detail_change)
        self.detail_situation = QLabel("")
        self.detail_situation.setObjectName("muted")
        self.detail_situation.setWordWrap(True)
        self._interval_buttons: dict[str, QPushButton] = {}
        self._range_buttons: dict[str, QPushButton] = {}
        controls = QHBoxLayout()
        controls.setSpacing(6)
        self._add_choices(controls, "Duración", INTERVALS, self._interval, self._interval_buttons, self._choose_interval)
        controls.addSpacing(14)
        self._add_choices(controls, "Rango", RANGES, self._chart_range, self._range_buttons, self._choose_range)
        controls.addStretch(1)
        self.range_move = QLabel("—")
        self.range_move.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.range_move.setToolTip("Diferencia del precio de la acción en el rango seleccionado.")
        controls.addWidget(self.range_move)
        self._fit_range()
        self.detail_chart = CandleChart(expandable=True)
        self.detail_chart.fit_requested.connect(self._toggle_chart_fit)
        self._overviews: list[_OverviewSlot] = []
        self._overview_gaps: list[_OverviewGap] = []
        for interval, range_id in OVERVIEWS:
            if self._overviews:
                self._overview_gaps.append(_OverviewGap())
            slot = _OverviewSlot(interval, range_id)
            slot.clicked.connect(self._choose_overview)
            self._overviews.append(slot)
        self._overview_column = _OverviewColumn(self._overviews, self._overview_gaps)
        chart_side = QVBoxLayout()
        chart_side.setContentsMargins(0, 0, 0, 0)
        chart_side.setSpacing(8)
        chart_side.addWidget(self.detail_chart, 1)
        self.detail_facts = QWidget()
        grid = QGridLayout(self.detail_facts)
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(6)
        self.detail_values: dict[str, QLabel] = {}
        labels = (
            "Aportación",
            "Precio compra",
            "Títulos",
            "Precio actual",
            "Valor actual",
            "Resultado",
            "Resultado %",
            "Día y hora",
            "Sesión compra",
            "Sesión actual",
        )
        for index, name in enumerate(labels):
            caption = QLabel(name)
            caption.setObjectName("muted")
            value = QLabel("—")
            value.setWordWrap(True)
            value.setMinimumWidth(0)
            value.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            self.detail_values[name] = value
            row, column = divmod(index, 3)
            grid.addWidget(caption, row * 2, column)
            grid.addWidget(value, row * 2 + 1, column)
        chart_side.addWidget(self.detail_facts)
        body = QHBoxLayout()
        body.setSpacing(8)
        body.addLayout(chart_side, 1)
        body.addWidget(self._overview_column)
        layout.addLayout(head)
        layout.addWidget(self.detail_situation)
        layout.addLayout(controls)
        layout.addLayout(body, 1)
        self._sync_chart_fit()
        self.detail.hide()
        return self.detail

    def _toggle_chart_fit(self) -> None:
        self._chart_expanded = not self._chart_expanded
        self._sync_chart_fit()

    def _sync_chart_fit(self) -> None:
        self.detail_facts.setVisible(not self._chart_expanded)
        expanded = self._chart_expanded
        self.detail_chart.set_fit(
            chart_fit_icon(current_palette().muted, expanded),
            "Restaurar la gráfica" if expanded else "Ampliar la gráfica",
        )

    def _buy(self) -> None:
        if self._running():
            return
        try:
            orders = parse_orders(self.tickers.text(), self._purchase_default())
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        moment = self._chosen_moment()
        if moment > datetime.now().astimezone() + timedelta(minutes=1):
            self.note.setText("Esa hora todavía no ha llegado.")
            return
        self._orders = orders
        self._bought_at = moment
        symbols = [symbol for symbol, _amount in orders]
        self.note.setText("Descargando el precio de " + ", ".join(symbols) + "…")
        self._start(symbols)

    def apply_book(self, book: MarketBook | None) -> None:
        self._market_quotes = {} if book is None else _quotes_from_book(book)
        if self.portfolio.adopt_names(self._market_quotes):
            save_portfolio(self.portfolio, portfolio_path())
        if self._running():
            return
        rows = self.portfolio.valuate(self._market_quotes)
        self._show(rows)
        if not rows:
            return
        total = sum(row.result or 0 for row in rows if row.result is not None)
        self.note.setText(
            f"{len(rows)} compras. Resultado {total:,.2f} USD. "
            "Pulsa una gráfica para abrirla en detalle."
        )

    def _start(self, symbols: list[str]) -> None:
        self._set_busy(True)
        self._worker = _QuoteWorker(symbols, self._bought_at or self._chosen_moment())
        self._worker.finished_ok.connect(self._on_quotes)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(lambda: self._set_busy(False))
        self._worker.start()

    def _on_quotes(self, quotes: object) -> None:
        if not isinstance(quotes, dict):
            return
        loaded = _with_company_names(quotes, self._market_quotes)
        notes = self.portfolio.buy(self._orders, loaded, bought_at=self._bought_at)
        save_portfolio(self.portfolio, portfolio_path())
        self.tickers.clear()
        self._show(self.portfolio.valuate(_prefer_market(self._market_quotes, loaded)))
        self.note.setText(" ".join(notes) if notes else "No se añadió ninguna compra.")

    def _on_failed(self, message: str) -> None:
        self.note.setText(f"No se pudieron descargar los precios: {message}")

    def _running(self) -> bool:
        return self._worker is not None and self._worker.isRunning()

    def _set_busy(self, busy: bool) -> None:
        self.buy_button.setEnabled(not busy)
        self.tickers.setEnabled(not busy)
        self.amount.setEnabled(not busy)
        self.use_purchase_amount.setEnabled(not busy)
        self.purchase_amount.setEnabled(not busy and self.use_purchase_amount.isChecked())
        self.buy_date.setEnabled(not busy)
        self.buy_time.setEnabled(not busy)

    def _show(self, rows: list[Valuation]) -> None:
        self._rows = rows
        symbols = {row.symbol for row in rows}
        if self._selected not in symbols:
            self._selected = None
        self._rebuild_cards()
        self._paint_summary(rows)
        self._paint_detail()

    def refresh_theme(self) -> None:
        self.detail_chart.apply_scale()
        self._sync_chart_fit()
        for slot in self._overviews:
            slot.apply_scale()
        for gap in self._overview_gaps:
            gap.apply_scale()
        self._overview_column.apply_scale()
        self._show(self._rows)

    def _toggle_purchase_amount(self, checked: bool) -> None:
        self.purchase_amount.setVisible(checked)
        self.purchase_unit.setVisible(checked)
        self.purchase_amount.setEnabled(checked and not self._running())
        if checked:
            self.purchase_amount.setValue(self.amount.value())
            self.purchase_amount.setFocus()

    def _purchase_default(self) -> float:
        if self.use_purchase_amount.isChecked():
            return float(self.purchase_amount.value())
        return float(self.amount.value())

    def _chosen_moment(self) -> datetime:
        day = self.buy_date.date()
        clock = self.buy_time.time()
        zone = datetime.now().astimezone().tzinfo
        return datetime(day.year(), day.month(), day.day(), clock.hour(), clock.minute(), tzinfo=zone)

    def _sync_hint(self) -> None:
        self.when_hint.setText(order_clock(self._chosen_moment()))

    def _select(self, symbol: str) -> None:
        self._selected = symbol
        row = next((item for item in self._rows if item.symbol == symbol), None)
        if row is not None:
            self._interval = default_interval(row.buy_at)
            self._chart_range = "actual"
            self._check(self._interval_buttons, self._interval)
            self._check(self._range_buttons, self._chart_range)
            self._fit_range()
        self._paint_detail()

    def _close_detail(self) -> None:
        self._selected = None
        self._paint_detail()

    def _rebuild_cards(self) -> None:
        while self.board_layout.count():
            item = self.board_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self._cards = []
        columns = 3
        for index, row in enumerate(self._rows):
            card = _CourseCard(row, _series_for(row))
            card.clicked.connect(self._select)
            self._cards.append(card)
            self.board_layout.addWidget(card, index // columns, index % columns)
        for column in range(columns):
            self.board_layout.setColumnStretch(column, 1)
        self.board_layout.setRowStretch(self.board_layout.rowCount(), 1)

    def _paint_summary(self, rows: list[Valuation]) -> None:
        priced = [row for row in rows if row.result is not None]
        if not priced:
            self.summary.setText("")
            return
        total = sum(row.result or 0 for row in priced)
        contribution = sum(row.contribution for row in priced)
        percent = total / contribution * 100 if contribution else 0
        color = _tone_color(total)
        self.summary.setText(f"Resultado {total:+,.2f} USD · {percent:+.2f}%")
        self.summary.setStyleSheet(
            f"color: {color}; background: transparent; font-size: {px(18)}px; font-weight: 600;"
        )

    def _paint_detail(self) -> None:
        row = next((item for item in self._rows if item.symbol == self._selected), None)
        if row is None:
            self._candle_token += 1
            self._candle_key = None
            self.detail.hide()
            self.board_scroll.show()
            return
        self.board_scroll.hide()
        self.detail.show()
        palette = current_palette()
        result_color = _tone_color(row.result)
        self.detail_title.setText(f"{row.symbol} · {row.name}")
        self.detail_title.setStyleSheet(f"color: {palette.text}; background: transparent;")
        change = "—" if row.result_pct is None else f"{row.result_pct:+.2f}%"
        self.detail_change.setText(change)
        self.detail_change.setStyleSheet(
            f"color: {result_color}; background: transparent; font-size: {px(22)}px; font-weight: 700;"
        )
        self.detail_situation.setText(row.situation)
        values = {
            "Aportación": f"{row.contribution:,.2f} USD",
            "Precio compra": f"{row.buy_price:,.2f}",
            "Títulos": f"{row.shares:,.4f}",
            "Precio actual": _blank(row.current_price),
            "Valor actual": _blank(row.market_value),
            "Resultado": _signed(row.result),
            "Resultado %": _signed(row.result_pct, suffix="%"),
            "Día y hora": order_clock(row.buy_at),
            "Sesión compra": row.buy_session.isoformat(),
            "Sesión actual": "—" if row.current_session is None else row.current_session.isoformat(),
        }
        for name, text in values.items():
            label = self.detail_values[name]
            label.setText(text)
            if name in {"Resultado", "Resultado %"}:
                label.setStyleSheet(f"color: {result_color}; background: transparent; font-weight: 600;")
            else:
                label.setStyleSheet(f"color: {palette.text}; background: transparent;")
        if row.symbol != self._overview_key:
            self._reload_overviews(row)
        self._mark_overview()
        key = (row.symbol, self._interval, self._chart_range)
        if key != self._candle_key:
            self._reload_candles(row)
        else:
            self.detail_chart.update()

    def _add_choices(
        self,
        row: QHBoxLayout,
        caption: str,
        options: tuple[tuple[str, str], ...],
        current: str,
        store: dict[str, QPushButton],
        handler,
    ) -> None:
        label = QLabel(caption)
        label.setObjectName("muted")
        row.addWidget(label)
        group = QButtonGroup(self)
        group.setExclusive(True)
        for key, text in options:
            button = QPushButton(text)
            button.setObjectName("chip")
            button.setCheckable(True)
            button.setChecked(key == current)
            button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            button.clicked.connect(lambda _checked=False, chosen=key: handler(chosen))
            group.addButton(button)
            row.addWidget(button)
            store[key] = button

    def _check(self, buttons: dict[str, QPushButton], key: str) -> None:
        button = buttons.get(key)
        if button is not None:
            button.setChecked(True)

    def _choose_interval(self, key: str) -> None:
        self._interval = key
        self._fit_range()
        self._mark_overview()
        row = next((item for item in self._rows if item.symbol == self._selected), None)
        if row is not None:
            self._reload_candles(row)

    def _choose_range(self, key: str) -> None:
        if not range_allowed(self._interval, key):
            return
        self._chart_range = key
        self._mark_overview()
        row = next((item for item in self._rows if item.symbol == self._selected), None)
        if row is not None:
            self._reload_candles(row)

    def _choose_overview(self, interval: str, range_id: str) -> None:
        if not range_allowed(interval, range_id):
            return
        self._interval = interval
        self._chart_range = range_id
        self._fit_range()
        self._check(self._interval_buttons, self._interval)
        self._check(self._range_buttons, self._chart_range)
        self._mark_overview()
        row = next((item for item in self._rows if item.symbol == self._selected), None)
        if row is not None:
            self._reload_candles(row)

    def _mark_overview(self) -> None:
        for slot in self._overviews:
            slot.set_selected(slot.interval == self._interval and slot.range_id == self._chart_range)

    def _reload_overviews(self, row: Valuation) -> None:
        self._overview_key = row.symbol
        self._overview_token += 1
        token = self._overview_token
        for slot in self._overviews:
            slot.show_loading()
        worker = _OverviewWorker(token, row.symbol, row.buy_at)
        worker.finished_ok.connect(self._on_overviews)
        self._overview_worker = worker
        worker.start()

    def _on_overviews(self, token: int, payload: object) -> None:
        if token != self._overview_token or not isinstance(payload, list):
            return
        row = next((item for item in self._rows if item.symbol == self._overview_key), None)
        buy = None if row is None else row.buy_price
        current = None if row is None else row.current_price
        for slot, item in zip(self._overviews, payload):
            frame, error = item
            slot.show_candles(frame, error, buy, current)
        self._mark_overview()

    def _fit_range(self) -> None:
        for key, button in self._range_buttons.items():
            button.setEnabled(range_allowed(self._interval, key))
        if range_allowed(self._interval, self._chart_range):
            return
        self._chart_range = longest_allowed(self._interval)
        self._check(self._range_buttons, self._chart_range)

    def _reload_candles(self, row: Valuation) -> None:
        self._candle_key = (row.symbol, self._interval, self._chart_range)
        self._candle_token += 1
        token = self._candle_token
        self.detail_chart.set_status("Cargando velas…")
        self.range_move.setText("—")
        self.range_move.setStyleSheet("background: transparent;")
        worker = _CandleWorker(token, row.symbol, self._interval, self._chart_range, row.buy_at)
        worker.finished_ok.connect(self._on_candles)
        self._candle_worker = worker
        worker.start()

    def _on_candles(self, token: int, frame: object, note: str, error: str) -> None:
        if token != self._candle_token:
            return
        if error:
            self.detail_chart.set_status(error)
            self.range_move.setText("—")
            return
        row = next((item for item in self._rows if item.symbol == self._selected), None)
        buy = None if row is None else row.buy_price
        current = None if row is None else row.current_price
        if frame is None or getattr(frame, "empty", True):
            self.detail_chart.set_status("Sin velas en ese rango.")
            self.range_move.setText("—")
            return
        self._paint_range_move(frame, buy, current)
        self.detail_chart.set_candles(frame, buy, note, self._interval, self._chart_range)

    def _paint_range_move(self, frame: object, buy: float | None, current: float | None) -> None:
        change = range_change(frame, self._chart_range, buy, current)
        if change is None:
            self.range_move.setText("—")
            self.range_move.setStyleSheet(f"color: {current_palette().muted}; background: transparent;")
            return
        diff, percent = change
        self.range_move.setText(f"{diff:+,.2f} · {percent:+.2f}%")
        self.range_move.setStyleSheet(
            f"color: {_tone_color(diff)}; background: transparent; font-weight: 700;"
        )


def _tone_color(result: float | None) -> str:
    palette = current_palette()
    if result is None or result == 0:
        return palette.muted
    return palette.gain if result > 0 else palette.loss


def _blank(value: float | None, suffix: str = "") -> str:
    if value is None:
        return "—"
    return f"{value:,.2f}{suffix}"


def _signed(value: float | None, suffix: str = "") -> str:
    if value is None:
        return "—"
    return f"{value:+,.2f}{suffix}"


def _series_for(row: Valuation) -> list[float]:
    frame = HistoryCache(cache_dir()).read(row.symbol)
    closes: list[float] = []
    if frame is not None and not frame.empty:
        try:
            since_buy = frame[frame.index.date >= row.buy_session]
        except (AttributeError, TypeError):
            since_buy = frame
        chosen = since_buy if len(since_buy) >= 2 else frame.tail(40)
        closes = [float(value) for value in chosen["close"].tolist()]
    return position_course(closes, row.buy_price, row.current_price)


class _OverviewSlot(QFrame):
    clicked = pyqtSignal(str, str)

    def __init__(self, interval: str, range_id: str) -> None:
        super().__init__()
        self.interval = interval
        self.range_id = range_id
        self._percent: float | None = None
        self._has_change = False
        self.setObjectName("overviewCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(1)
        self.caption = QLabel(overview_label(interval, range_id))
        self.caption.setObjectName("muted")
        self.change = QLabel("—")
        self.change.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.chart = CandleChart(compact=True)
        layout.addWidget(self.caption)
        layout.addWidget(self.change)
        layout.addWidget(self.chart, 1)
        for child in self.findChildren(QWidget):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.apply_scale()

    def apply_scale(self) -> None:
        self.setFixedWidth(px(148))
        self.chart.apply_scale()
        self._paint_change()
        self._fit_to_chart()

    def _fit_to_chart(self) -> None:
        """Alto fijo de la miniatura. Si no cabe, se oculta; no se aplasta."""
        hint = max(self.layout().sizeHint().height(), 1)
        self.setFixedHeight(hint)

    def show_loading(self) -> None:
        self._has_change = False
        self._percent = None
        self.chart.set_status("…")
        self._paint_change()

    def show_candles(self, frame: object, error: str, buy: float | None, current: float | None) -> None:
        if error or frame is None or getattr(frame, "empty", True):
            self._has_change = False
            self._percent = None
            self.chart.set_status("Sin velas")
            self._paint_change()
            return
        change = range_change(frame, self.range_id, buy, current)
        if change is None:
            self._has_change = False
            self._percent = None
        else:
            self._has_change = True
            _diff, self._percent = change
        self._paint_change()
        self.chart.set_candles(frame, buy, "", self.interval, self.range_id)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)

    def _paint_change(self) -> None:
        if not self._has_change or self._percent is None:
            self.change.setText("—")
            self.change.setStyleSheet(
                f"color: {current_palette().muted}; background: transparent; font-size: {px(11)}px;"
            )
            return
        self.change.setText(f"{self._percent:+.1f}%")
        self.change.setStyleSheet(
            f"color: {_tone_color(self._percent)}; background: transparent; font-size: {px(11)}px; font-weight: 700;"
        )

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.interval, self.range_id)
        super().mousePressEvent(event)


class _OverviewColumn(QWidget):
    """Columna de miniaturas. Si falta alto, oculta las de abajo."""

    def __init__(self, slots: list[_OverviewSlot], gaps: list[_OverviewGap]) -> None:
        super().__init__()
        self._slots = slots
        self._gaps = gaps
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Ignored)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        for index, slot in enumerate(slots):
            if index:
                layout.addWidget(gaps[index - 1])
            layout.addWidget(slot)
        layout.addStretch(1)
        self.apply_scale()

    def apply_scale(self) -> None:
        width = self._slots[0].width() if self._slots else px(148)
        self.setFixedWidth(width)
        self.fit()

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.width() or px(148), 0)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.fit()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.fit()

    def visible_count(self, height: int) -> int:
        used = 0
        count = 0
        for index, slot in enumerate(self._slots):
            need = slot.maximumHeight()
            extra = 0 if index == 0 else self._gaps[index - 1].minimumHeight()
            if used + extra + need > height:
                break
            used += extra + need
            count += 1
        return count

    def fit(self) -> None:
        visible = self.visible_count(self.height())
        for index, slot in enumerate(self._slots):
            show = index < visible
            slot.setVisible(show)
            if index:
                self._gaps[index - 1].setVisible(show)


class _OverviewGap(QWidget):
    """Hueco fijo entre miniaturas. No se cierra cuando la columna se acorta."""

    def __init__(self) -> None:
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self.apply_scale()

    def apply_scale(self) -> None:
        self.setFixedHeight(px(6))


class _CourseCard(QFrame):
    clicked = pyqtSignal(str)

    def __init__(self, row: Valuation, series: list[float]) -> None:
        super().__init__()
        self.symbol = row.symbol
        self.setObjectName("courseCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(px(180), px(156))
        if row.result is not None and row.result > 0:
            tone = "gain"
        elif row.result is not None and row.result < 0:
            tone = "loss"
        else:
            tone = "flat"
        self.setProperty("tone", tone)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(2)
        head = QHBoxLayout()
        symbol = QLabel(row.symbol)
        palette = current_palette()
        symbol.setStyleSheet(
            f"font-size: {px(16)}px; font-weight: 700; background: transparent; color: {palette.text};"
        )
        change = QLabel("—" if row.result_pct is None else f"{row.result_pct:+.2f}%")
        color = _tone_color(row.result)
        change.setStyleSheet(
            f"color: {color}; font-size: {px(18)}px; font-weight: 700; background: transparent;"
        )
        head.addWidget(symbol)
        head.addStretch(1)
        head.addWidget(change)
        name = QLabel(row.name)
        name.setObjectName("muted")
        name.setWordWrap(True)
        name.setMinimumWidth(0)
        name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        chart = CourseChart()
        chart.set_course(series, row.buy_price, row.contribution, row.market_value)
        prices = QLabel(f"{row.buy_price:,.2f}  →  {_blank(row.current_price)}")
        prices.setObjectName("muted")
        layout.addLayout(head)
        layout.addWidget(name)
        layout.addWidget(chart, 1)
        layout.addWidget(prices)
        for child in self.findChildren(QWidget):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.symbol)
        super().mousePressEvent(event)


def _quotes_from_book(book: MarketBook) -> dict[str, ImportedQuote]:
    session = as_ny(book.updated_at).date()
    return {
        quote.symbol: ImportedQuote(
            symbol=quote.symbol,
            name=clean_company_name(quote.name, quote.symbol),
            session_date=session,
            close=quote.price,
            change_pct=quote.change_pct,
        )
        for quote in book.quotes.values()
    }


def _with_company_names(
    purchase: dict[str, ImportedQuote],
    market: dict[str, ImportedQuote],
) -> dict[str, ImportedQuote]:
    named: dict[str, ImportedQuote] = {}
    for symbol, quote in purchase.items():
        known = market.get(symbol)
        if known is None or not known.name.strip() or known.name.upper() == symbol.upper():
            named[symbol] = quote
            continue
        named[symbol] = ImportedQuote(
            symbol=quote.symbol,
            name=known.name,
            session_date=quote.session_date,
            close=quote.close,
            sma_200=quote.sma_200,
            rsi_14=quote.rsi_14,
            change_pct=quote.change_pct,
        )
    return named


def _prefer_market(
    market: dict[str, ImportedQuote],
    purchase: dict[str, ImportedQuote],
) -> dict[str, ImportedQuote]:
    merged = dict(market)
    for symbol, quote in purchase.items():
        merged.setdefault(symbol, quote)
    return merged

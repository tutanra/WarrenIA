"""Página de simulación: cada compra muestra su recorrido y, al pulsarla, el detalle."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from PyQt6.QtCore import QDate, QSize, QTime, Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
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
from warrenia.simulation.course import closes_since_buy, position_course
from warrenia.simulation.orders import parse_one_symbol, parse_orders
from warrenia.simulation.portfolio import (
    Portfolio,
    Position,
    Valuation,
    load_portfolio,
    save_portfolio,
    summarize_results,
)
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


class _HistoryWorker(QThread):
    finished_ok = pyqtSignal(object)

    def __init__(self, positions: list[tuple[str, datetime]]) -> None:
        super().__init__()
        self.positions = positions

    def run(self) -> None:
        courses: dict[str, list[float]] = {}
        try:
            from warrenia.simulation.market import store_missing_histories

            store_missing_histories([symbol for symbol, _bought in self.positions])
        except Exception:
            pass
        for symbol, bought_at in self.positions:
            try:
                frame, _note = load_candles(symbol, default_interval(bought_at), "actual", bought_at)
            except Exception:
                continue
            if frame is None or getattr(frame, "empty", True):
                continue
            courses[symbol] = [float(value) for value in frame["close"].tolist()]
        self.finished_ok.emit(courses)


class _QuoteWorker(QThread):
    finished_ok = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(
        self,
        orders: list[tuple[str, float]],
        moment: datetime,
        stated: tuple[float, float] | None = None,
        currency: str = "USD",
    ) -> None:
        super().__init__()
        self.orders = orders
        self.moment = moment
        self.stated = stated
        self.currency = currency

    def run(self) -> None:
        try:
            from warrenia.simulation.market import cached_closes, prepare_purchase, prepare_stated_purchase

            if self.stated is None:
                orders, quotes, notes = prepare_purchase(self.orders, self.moment, self.currency)
                shares: dict[str, float] = {}
            else:
                symbol = self.orders[0][0]
                orders, quotes, notes, shares = prepare_stated_purchase(
                    symbol,
                    self.stated[0],
                    self.stated[1],
                    self.moment,
                    self.currency,
                )
            latest = cached_closes(
                [item for item, _amount in orders],
                {item: quote.currency for item, quote in quotes.items()},
            )
            self.finished_ok.emit(
                {"orders": orders, "quotes": quotes, "notes": notes, "shares": shares, "latest": latest}
            )
        except Exception as exc:
            self.failed.emit(str(exc))


class SimulationPage(QWidget):
    purchased = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("page")
        self.portfolio = load_portfolio(portfolio_path())
        self._market_quotes: dict[str, ImportedQuote] = {}
        self._worker: _QuoteWorker | None = None
        self._history_worker: _HistoryWorker | None = None
        self._course_closes: dict[str, list[float]] = {}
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
            "Escribe un ticker o un ISIN, el día y la hora de la orden, y pulsa Comprar. "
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
        self.tickers.setPlaceholderText("AAPL, MSFT:800 o IE00B4ND3602")
        amount_label = QLabel("Aportación")
        amount_label.setObjectName("muted")
        self.amount_label = amount_label
        self.amount = _CompactAmount()
        self.amount.setRange(0, 100_000_000_000)
        self.amount.setDecimals(2)
        self.amount.setSingleStep(100)
        self.amount.setValue(1000)
        self.amount.setGroupSeparatorShown(True)
        self.amount.setToolTip("Importe en la divisa elegida para cada ticker que no lleve su propia cifra.")
        self.currency = QComboBox()
        self.currency.addItems(["USD", "EUR", "GBP"])
        self.currency.setToolTip("Divisa del importe, del precio y de la cotización.")
        self.price_unit = QLabel("USD")
        self.price_unit.setObjectName("muted")
        self.price_unit.setVisible(False)
        self.currency.currentTextChanged.connect(self.price_unit.setText)
        top.addWidget(tickers_label)
        top.addWidget(self.tickers, 1)
        self.use_purchase_amount = QCheckBox("Importe de la compra")
        self.use_purchase_amount.setToolTip(
            "Oculta la aportación. La compra se registra con los títulos y el precio que indiques."
        )
        self.share_label = QLabel("Títulos")
        self.share_label.setObjectName("muted")
        self.share_label.setVisible(False)
        self.share_count = _CompactAmount()
        self.share_count.setRange(0, 100_000_000_000)
        self.share_count.setDecimals(4)
        self.share_count.setSingleStep(1)
        self.share_count.setValue(0)
        self.share_count.setGroupSeparatorShown(True)
        self.share_count.setVisible(False)
        self.share_count.setToolTip("Número de títulos de esta compra.")
        self.price_label = QLabel("Precio")
        self.price_label.setObjectName("muted")
        self.price_label.setVisible(False)
        self.buy_price = _CompactAmount()
        self.buy_price.setRange(0, 100_000_000_000)
        self.buy_price.setDecimals(4)
        self.buy_price.setSingleStep(0.01)
        self.buy_price.setValue(0)
        self.buy_price.setGroupSeparatorShown(True)
        self.buy_price.setVisible(False)
        self.buy_price.setToolTip("Precio de compra de cada título, en la divisa elegida.")
        self.use_purchase_amount.toggled.connect(self._toggle_purchase_amount)
        top.addWidget(amount_label)
        top.addWidget(self.amount)
        top.addWidget(self.currency)
        top.addWidget(self.use_purchase_amount)
        top.addWidget(self.share_label)
        top.addWidget(self.share_count)
        top.addWidget(self.price_label)
        top.addWidget(self.buy_price)
        top.addWidget(self.price_unit)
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
        self.edit_button = QPushButton("Modificar")
        self.edit_button.clicked.connect(self._edit_selected)
        self.delete_button = QPushButton("Borrar")
        self.delete_button.clicked.connect(self._delete_selected)
        head.addWidget(self.edit_button)
        head.addWidget(self.delete_button)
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
            "Divisa",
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
        if self.use_purchase_amount.isChecked():
            self._buy_stated()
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
        self._start(orders)

    def _buy_stated(self) -> None:
        try:
            symbol = parse_one_symbol(self.tickers.text())
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        shares = float(self.share_count.value())
        price = float(self.buy_price.value())
        if shares <= 0:
            self.note.setText("Indica cuántos títulos.")
            return
        if price <= 0:
            self.note.setText("Indica el precio de compra.")
            return
        moment = self._chosen_moment()
        if moment > datetime.now().astimezone() + timedelta(minutes=1):
            self.note.setText("Esa hora todavía no ha llegado.")
            return
        self._orders = [(symbol, shares * price)]
        self._bought_at = moment
        self.note.setText(f"Registrando la compra de {symbol}…")
        self._start(self._orders, (shares, price))

    def export_portfolio(self, path: Path) -> int:
        save_portfolio(self.portfolio, path)
        return len(self.portfolio.positions)

    def import_portfolio(self, path: Path) -> int:
        if not path.is_file():
            raise ValueError("El archivo no existe.")
        loaded = load_portfolio(path)
        self.portfolio = loaded
        save_portfolio(self.portfolio, portfolio_path())
        self._course_closes = {}
        self._selected = None
        self._show(self.portfolio.valuate(self._market_quotes))
        count = len(loaded.positions)
        self.note.setText(f"Simulación importada: {count} compras.")
        return count

    def apply_book(self, book: MarketBook | None) -> None:
        incoming = {} if book is None else _quotes_from_book(book)
        self._market_quotes = keep_position_quotes(
            incoming,
            self._market_quotes,
            list(self.portfolio.positions),
        )
        if self.portfolio.adopt_names(self._market_quotes):
            save_portfolio(self.portfolio, portfolio_path())
        if self._running():
            return
        rows = self.portfolio.valuate(self._market_quotes)
        self._show(rows)
        if not rows:
            return
        text, _tone = summarize_results(rows)
        if text:
            self.note.setText(f"{len(rows)} compras. {text}. Pulsa una gráfica para abrirla en detalle.")

    def _start(self, orders: list[tuple[str, float]], stated: tuple[float, float] | None = None) -> None:
        self._set_busy(True)
        self._worker = _QuoteWorker(orders, self._bought_at or self._chosen_moment(), stated, self._chosen_currency())
        self._worker.finished_ok.connect(self._on_quotes)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(lambda: self._set_busy(False))
        self._worker.start()

    def _on_quotes(self, payload: object) -> None:
        if not isinstance(payload, dict):
            return
        if "quotes" in payload and "orders" in payload:
            quotes = payload["quotes"]
            orders = payload["orders"]
            prefix = [str(note) for note in payload.get("notes") or []]
            shares = payload.get("shares") if isinstance(payload.get("shares"), dict) else None
        else:
            quotes = payload
            orders = self._orders
            prefix = []
            shares = None
        if not isinstance(quotes, dict) or not isinstance(orders, list):
            return
        self._orders = orders
        latest = payload.get("latest") if isinstance(payload.get("latest"), dict) else {}
        if latest:
            self._market_quotes = keep_position_quotes(self._market_quotes, latest, list(latest))
        loaded = _with_company_names(quotes, self._market_quotes)
        notes = self.portfolio.buy(self._orders, loaded, bought_at=self._bought_at, shares_for=shares)
        save_portfolio(self.portfolio, portfolio_path())
        if notes:
            self.tickers.clear()
            self._selected = None
        self._show(self.portfolio.valuate(_prefer_market(self._market_quotes, loaded)))
        bought = " ".join(str(note) for note in notes)
        self.note.setText(" ".join(part for part in (" ".join(prefix), bought) if part) or "No se añadió ninguna compra.")
        if notes:
            self.purchased.emit()

    def _on_failed(self, message: str) -> None:
        self.note.setText(f"No se pudieron descargar los precios: {message}")

    def _running(self) -> bool:
        return self._worker is not None and self._worker.isRunning()

    def _set_busy(self, busy: bool) -> None:
        self.buy_button.setEnabled(not busy)
        self.tickers.setEnabled(not busy)
        self.amount.setEnabled(not busy and not self.use_purchase_amount.isChecked())
        self.use_purchase_amount.setEnabled(not busy)
        stated = not busy and self.use_purchase_amount.isChecked()
        self.share_count.setEnabled(stated)
        self.buy_price.setEnabled(stated)
        self.buy_date.setEnabled(not busy)
        self.buy_time.setEnabled(not busy)
        self.edit_button.setEnabled(not busy)
        self.delete_button.setEnabled(not busy)

    def _show(self, rows: list[Valuation]) -> None:
        self._rows = rows
        symbols = {row.symbol for row in rows}
        if self._selected not in symbols:
            self._selected = None
        self._rebuild_cards()
        self._paint_summary(rows)
        self._paint_detail()
        self._ensure_histories()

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
        self.amount_label.setVisible(not checked)
        self.amount.setVisible(not checked)
        self.share_label.setVisible(checked)
        self.share_count.setVisible(checked)
        self.price_label.setVisible(checked)
        self.buy_price.setVisible(checked)
        self.price_unit.setVisible(checked)
        running = self._running()
        self.share_count.setEnabled(checked and not running)
        self.buy_price.setEnabled(checked and not running)
        if checked:
            self.share_count.setFocus()

    def _purchase_default(self) -> float:
        if self.use_purchase_amount.isChecked():
            return float(self.share_count.value() * self.buy_price.value())
        return float(self.amount.value())

    def _chosen_currency(self) -> str:
        return self.currency.currentText() or "USD"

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

    def _edit_selected(self) -> None:
        if self._selected:
            self._edit_position(self._selected)

    def _delete_selected(self) -> None:
        if self._selected:
            self._delete_position(self._selected)

    def _edit_position(self, symbol: str) -> None:
        if self._running():
            return
        position = self.portfolio.positions.get(symbol)
        if position is None:
            return
        dialog = _EditPosition(position, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        moment = dialog.moment()
        if moment > datetime.now().astimezone() + timedelta(minutes=1):
            self.note.setText("Esa hora todavía no ha llegado.")
            return
        try:
            self.portfolio.revise(symbol, dialog.shares(), dialog.price(), moment)
        except (KeyError, ValueError) as exc:
            self.note.setText(str(exc))
            return
        save_portfolio(self.portfolio, portfolio_path())
        if self._selected == symbol:
            updated = self.portfolio.positions[symbol]
            self._interval = default_interval(updated.buy_at)
            self._chart_range = "actual"
            self._check(self._interval_buttons, self._interval)
            self._check(self._range_buttons, self._chart_range)
            self._fit_range()
            self._candle_key = None
            self._overview_key = None
        self._show(self.portfolio.valuate(self._market_quotes))
        self.note.setText(f"{symbol} actualizado.")

    def _delete_position(self, symbol: str) -> None:
        if self._running():
            return
        if symbol not in self.portfolio.positions:
            return
        answer = QMessageBox.question(
            self,
            "Borrar compra",
            f"Se elimina {symbol} de la simulación.",
            QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Ok:
            return
        self.portfolio.remove(symbol)
        self._course_closes.pop(symbol, None)
        save_portfolio(self.portfolio, portfolio_path())
        if self._selected == symbol:
            self._selected = None
        self._show(self.portfolio.valuate(self._market_quotes))
        self.note.setText(f"{symbol} eliminado.")

    def _series_for(self, row: Valuation) -> list[float]:
        closes = self._course_closes.get(row.symbol)
        if not closes or len(closes) < 2:
            frame = HistoryCache(cache_dir()).read(row.symbol)
            closes = closes_since_buy(frame, row.buy_session)
        return position_course(closes, row.buy_price, row.current_price)

    def _ensure_histories(self) -> None:
        if self._history_worker is not None and self._history_worker.isRunning():
            return
        from warrenia.simulation.market import symbols_missing_history

        missing = symbols_missing_history(list(self.portfolio.positions))
        pending = [
            (symbol, position.buy_at)
            for symbol, position in self.portfolio.positions.items()
            if symbol not in self._course_closes or symbol in missing
        ]
        if not pending:
            return
        self._history_worker = _HistoryWorker(pending)
        self._history_worker.finished_ok.connect(self._on_histories)
        self._history_worker.start()

    def _on_histories(self, courses: object) -> None:
        if isinstance(courses, dict):
            for symbol, closes in courses.items():
                if isinstance(closes, list) and closes:
                    self._course_closes[str(symbol)] = [float(value) for value in closes]
        self._rebuild_cards()

    def _rebuild_cards(self) -> None:
        while self.board_layout.count():
            item = self.board_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self._cards = []
        for row in range(self.board_layout.rowCount()):
            self.board_layout.setRowStretch(row, 0)
        columns = 3
        for index, row in enumerate(self._rows):
            card = _CourseCard(row, self._series_for(row))
            card.clicked.connect(self._select)
            card.edit_requested.connect(self._edit_position)
            card.delete_requested.connect(self._delete_position)
            self._cards.append(card)
            self.board_layout.addWidget(card, index // columns, index % columns)
        for column in range(columns):
            self.board_layout.setColumnStretch(column, 1)
        used = (len(self._rows) + columns - 1) // columns if self._rows else 0
        self.board_layout.setRowStretch(used, 1)
        self.board_layout.activate()
        self.board.updateGeometry()

    def _paint_summary(self, rows: list[Valuation]) -> None:
        text, tone = summarize_results(rows)
        if not text:
            self.summary.setText("")
            return
        self.summary.setText(text)
        self.summary.setStyleSheet(
            f"color: {_tone_color(tone)}; background: transparent; font-size: {px(18)}px; font-weight: 600;"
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
            "Aportación": _priced(row.contribution, row.currency),
            "Precio compra": _priced(row.buy_price, row.currency),
            "Títulos": f"{row.shares:,.4f}",
            "Divisa": row.currency,
            "Precio actual": _priced(row.current_price, row.currency),
            "Valor actual": _priced(row.market_value, row.currency),
            "Resultado": _priced(row.result, row.currency, signed=True),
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


def _priced(value: float | None, currency: str, signed: bool = False) -> str:
    if value is None:
        return "—"
    number = f"{value:+,.2f}" if signed else f"{value:,.2f}"
    return f"{number} {currency}" if currency else number


def _signed(value: float | None, suffix: str = "") -> str:
    if value is None:
        return "—"
    return f"{value:+,.2f}{suffix}"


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
    edit_requested = pyqtSignal(str)
    delete_requested = pyqtSignal(str)

    def __init__(self, row: Valuation, series: list[float]) -> None:
        super().__init__()
        self.symbol = row.symbol
        self.setObjectName("courseCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(px(180), px(188))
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
        chart.set_course(series, row.buy_price, row.contribution, row.market_value, row.currency)
        prices = QLabel(f"{_priced(row.buy_price, row.currency)}  →  {_priced(row.current_price, row.currency)}")
        prices.setObjectName("muted")
        actions = QHBoxLayout()
        actions.setSpacing(6)
        edit_button = QPushButton("Modificar")
        edit_button.setObjectName("chip")
        edit_button.clicked.connect(lambda: self.edit_requested.emit(self.symbol))
        delete_button = QPushButton("Borrar")
        delete_button.setObjectName("chip")
        delete_button.clicked.connect(lambda: self.delete_requested.emit(self.symbol))
        actions.addWidget(edit_button)
        actions.addWidget(delete_button)
        actions.addStretch(1)
        layout.addLayout(head)
        layout.addWidget(name)
        layout.addWidget(chart, 1)
        layout.addWidget(prices)
        layout.addLayout(actions)
        for child in self.findChildren(QWidget):
            if isinstance(child, QPushButton):
                continue
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.symbol)
        super().mousePressEvent(event)


class _EditPosition(QDialog):
    """Títulos, precio y momento de una compra ya registrada."""

    def __init__(self, position: Position, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Modificar {position.symbol}")
        self._currency = position.currency or "USD"
        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        local = position.buy_at.astimezone()
        self._shares = _CompactAmount()
        self._shares.setRange(0, 100_000_000_000)
        self._shares.setDecimals(4)
        self._shares.setSingleStep(1)
        self._shares.setValue(position.shares)
        self._price = _CompactAmount()
        self._price.setRange(0, 100_000_000_000)
        self._price.setDecimals(4)
        self._price.setSingleStep(0.01)
        self._price.setValue(position.buy_price)
        now = datetime.now().astimezone()
        self._day = QDateEdit()
        self._day.setCalendarPopup(True)
        self._day.setDisplayFormat("dd/MM/yyyy")
        self._day.setDate(QDate(local.year, local.month, local.day))
        self._day.setMaximumDate(QDate(now.year, now.month, now.day))
        self._clock = QTimeEdit()
        self._clock.setDisplayFormat("HH:mm")
        self._clock.setTime(QTime(local.hour, local.minute))
        self._amount = QLabel("")
        self._amount.setObjectName("muted")
        self._shares.valueChanged.connect(self._sync_amount)
        self._price.valueChanged.connect(self._sync_amount)
        self._sync_amount()
        form = QGridLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        form.addWidget(QLabel("Títulos"), 0, 0)
        form.addWidget(self._shares, 0, 1)
        form.addWidget(QLabel("Precio"), 1, 0)
        form.addWidget(self._price, 1, 1)
        form.addWidget(QLabel("Día"), 2, 0)
        form.addWidget(self._day, 2, 1)
        form.addWidget(QLabel("Hora"), 3, 0)
        form.addWidget(self._clock, 3, 1)
        layout.addLayout(form)
        layout.addWidget(self._amount)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        save = buttons.button(QDialogButtonBox.StandardButton.Save)
        if save is not None:
            save.setText("Guardar")
        cancel = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if cancel is not None:
            cancel.setText("Cancelar")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def shares(self) -> float:
        return float(self._shares.value())

    def price(self) -> float:
        return float(self._price.value())

    def moment(self) -> datetime:
        day = self._day.date()
        clock = self._clock.time()
        zone = datetime.now().astimezone().tzinfo
        return datetime(day.year(), day.month(), day.day(), clock.hour(), clock.minute(), tzinfo=zone)

    def _sync_amount(self) -> None:
        self._amount.setText(f"Aportación {self.shares() * self.price():,.2f} {self._currency}")

    def _accept(self) -> None:
        if self.shares() <= 0:
            self._amount.setText("Indica cuántos títulos.")
            return
        if self.price() <= 0:
            self._amount.setText("Indica el precio de compra.")
            return
        self.accept()


def keep_position_quotes(
    incoming: dict[str, ImportedQuote],
    previous: dict[str, ImportedQuote],
    symbols: list[str],
) -> dict[str, ImportedQuote]:
    """Conserva el precio de una compra si el listado nuevo todavía no la trae."""
    merged = dict(incoming)
    for symbol in symbols:
        if symbol not in merged and symbol in previous:
            merged[symbol] = previous[symbol]
    return merged


def _quotes_from_book(book: MarketBook) -> dict[str, ImportedQuote]:
    session = as_ny(book.updated_at).date()
    return {
        quote.symbol: ImportedQuote(
            symbol=quote.symbol,
            name=clean_company_name(quote.name, quote.symbol),
            session_date=session,
            close=quote.price,
            change_pct=quote.change_pct,
            currency=quote.currency or "USD",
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
            currency=quote.currency,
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

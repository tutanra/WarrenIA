"""Página de simulación: la compra usa el último cierre y el estado, el precio actual."""

from __future__ import annotations

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from warrenia.dashboard.model import MarketBook, clean_company_name
from warrenia.domain.calendar import as_ny
from warrenia.paths import portfolio_path
from warrenia.simulation.market import download_purchase_quotes
from warrenia.simulation.orders import parse_orders
from warrenia.simulation.portfolio import Portfolio, Valuation, load_portfolio, save_portfolio
from warrenia.simulation.sheet import ImportedQuote

TEXT = QColor("#E8E6E3")
GAIN = QColor("#8FCBB3")
LOSS = QColor("#E0A090")
HEADERS = (
    "Símbolo",
    "Nombre",
    "Aportación",
    "Precio compra",
    "Títulos",
    "Precio actual",
    "Valor actual",
    "Resultado",
    "Resultado %",
    "Sesión compra",
    "Sesión actual",
    "Situación",
)


class _NumberItem(QTableWidgetItem):
    def __init__(self, text: str, value: float) -> None:
        super().__init__(text)
        self.setData(Qt.ItemDataRole.UserRole, value)
        self.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def __lt__(self, other: QTableWidgetItem) -> bool:
        try:
            return float(self.data(Qt.ItemDataRole.UserRole)) < float(other.data(Qt.ItemDataRole.UserRole))
        except (TypeError, ValueError):
            return str(self.text()) < str(other.text())


class _QuoteWorker(QThread):
    finished_ok = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, symbols: list[str]) -> None:
        super().__init__()
        self.symbols = symbols

    def run(self) -> None:
        try:
            self.finished_ok.emit(download_purchase_quotes(self.symbols))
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
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(self._build_bar())
        self.note = QLabel(
            "Escribe uno o varios tickers y pulsa Comprar. El precio de compra es el último cierre. "
            "El precio actual sale del panel y se renueva cada 5 minutos."
        )
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        layout.addWidget(self._build_table(), 1)
        self._show(self.portfolio.valuate({}))

    def _build_bar(self) -> QWidget:
        frame = QFrame()
        frame.setObjectName("criteria")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(14, 10, 14, 10)
        tickers_label = QLabel("Tickers")
        tickers_label.setObjectName("muted")
        self.tickers = QLineEdit()
        self.tickers.setPlaceholderText("AAPL o AAPL, MSFT o AAPL:1500, MSFT:800")
        amount_label = QLabel("Aportación")
        amount_label.setObjectName("muted")
        self.amount = QDoubleSpinBox()
        self.amount.setRange(0, 100_000_000_000)
        self.amount.setDecimals(2)
        self.amount.setSingleStep(100)
        self.amount.setValue(1000)
        self.amount.setGroupSeparatorShown(True)
        self.amount.setToolTip("Importe en USD para cada ticker que no lleve su propia cifra.")
        unit = QLabel("USD")
        unit.setObjectName("muted")
        self.buy_button = QPushButton("Comprar")
        self.buy_button.setObjectName("primary")
        self.buy_button.clicked.connect(self._buy)
        layout.addWidget(tickers_label)
        layout.addWidget(self.tickers, 1)
        layout.addWidget(amount_label)
        layout.addWidget(self.amount)
        layout.addWidget(unit)
        layout.addWidget(self.buy_button)
        return frame

    def _build_table(self) -> QWidget:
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
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        self.table.setColumnWidth(0, 84)
        self.table.setColumnWidth(1, 220)
        for index in range(2, len(HEADERS) - 1):
            self.table.setColumnWidth(index, 120)
        layout.addWidget(self.table)
        return card

    def _buy(self) -> None:
        if self._running():
            return
        try:
            orders = parse_orders(self.tickers.text(), float(self.amount.value()))
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        self._orders = orders
        symbols = [symbol for symbol, _amount in orders]
        self.note.setText("Descargando el último cierre de " + ", ".join(symbols) + "…")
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
        self.note.setText(f"{len(rows)} compras. Resultado {total:,.2f} USD. El precio actual sale del panel.")

    def _start(self, symbols: list[str]) -> None:
        self._set_busy(True)
        self._worker = _QuoteWorker(symbols)
        self._worker.finished_ok.connect(self._on_quotes)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(lambda: self._set_busy(False))
        self._worker.start()

    def _on_quotes(self, quotes: object) -> None:
        if not isinstance(quotes, dict):
            return
        loaded = _with_company_names(quotes, self._market_quotes)
        notes = self.portfolio.buy(self._orders, loaded)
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

    def _show(self, rows: list[Valuation]) -> None:
        self.table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            result_color = TEXT
            if row.result is not None and row.result > 0:
                result_color = GAIN
            elif row.result is not None and row.result < 0:
                result_color = LOSS
            cells = [
                (row.symbol, row.symbol, False, TEXT),
                (row.name, row.name, False, TEXT),
                (f"{row.contribution:,.2f}", row.contribution, True, TEXT),
                (f"{row.buy_price:,.2f}", row.buy_price, True, TEXT),
                (f"{row.shares:,.4f}", row.shares, True, TEXT),
                (_blank(row.current_price), row.current_price or 0, True, TEXT),
                (_blank(row.market_value), row.market_value or 0, True, TEXT),
                (_blank(row.result), row.result or 0, True, result_color),
                (_blank(row.result_pct, suffix="%"), row.result_pct or 0, True, result_color),
                (row.buy_session.isoformat(), row.buy_session.isoformat(), False, TEXT),
                (
                    "—" if row.current_session is None else row.current_session.isoformat(),
                    "" if row.current_session is None else row.current_session.isoformat(),
                    False,
                    TEXT,
                ),
                (row.situation, row.situation, False, TEXT),
            ]
            for column, (text, value, numeric, color) in enumerate(cells):
                item: QTableWidgetItem
                if numeric:
                    item = _NumberItem(text, float(value))
                else:
                    item = QTableWidgetItem(text)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                item.setForeground(color)
                self.table.setItem(index, column, item)


def _blank(value: float | None, suffix: str = "") -> str:
    if value is None:
        return "—"
    return f"{value:,.2f}{suffix}"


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

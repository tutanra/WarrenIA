"""Aviso y descarga de una versión nueva."""

from __future__ import annotations

import tempfile
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import QMessageBox, QProgressDialog, QWidget

from warrenia import __version__
from warrenia.updating import UpdateOffer, apply_update, download_asset, fetch_offer


class _CheckWorker(QThread):
    found = pyqtSignal(object)

    def run(self) -> None:
        try:
            self.found.emit(fetch_offer(__version__))
        except Exception:
            self.found.emit(None)


class _DownloadWorker(QThread):
    progress = pyqtSignal(int, int)
    finished_ok = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, offer: UpdateOffer, destination: Path) -> None:
        super().__init__()
        self.offer = offer
        self.destination = destination

    def run(self) -> None:
        try:
            download_asset(self.offer, self.destination, lambda done, total: self.progress.emit(done, total))
            self.finished_ok.emit(str(self.destination))
        except Exception as exc:
            self.failed.emit(str(exc))


class UpdateController:
    def __init__(self, window: QWidget) -> None:
        self.window = window
        self.offer: UpdateOffer | None = None
        self._check: _CheckWorker | None = None
        self._download: _DownloadWorker | None = None
        self._progress: QProgressDialog | None = None
        button = getattr(window, "update_button", None)
        if button is not None:
            button.clicked.connect(self.install)

    def start(self) -> None:
        if self._check is not None and self._check.isRunning():
            return
        self._check = _CheckWorker()
        self._check.found.connect(self._on_found)
        self._check.start()

    def _on_found(self, offer: object) -> None:
        if not isinstance(offer, UpdateOffer):
            return
        self.offer = offer
        button = getattr(self.window, "update_button", None)
        if button is not None:
            button.setVisible(True)
            button.setText(f"Actualizar a {offer.release.version}")
        answer = QMessageBox.question(
            self.window,
            "Actualización",
            f"Hay una versión nueva, {offer.release.version}. "
            "¿Quieres instalarla ahora? WarrenIA se cerrará y volverá a abrirse.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.install()

    def install(self) -> None:
        if self.offer is None or (self._download is not None and self._download.isRunning()):
            return
        destination = Path(tempfile.gettempdir()) / self.offer.asset.name
        self._progress = QProgressDialog("Descargando la actualización…", "", 0, 100, self.window)
        self._progress.setWindowTitle("WarrenIA")
        self._progress.setCancelButton(None)
        self._progress.setMinimumDuration(0)
        self._progress.setValue(0)
        self._download = _DownloadWorker(self.offer, destination)
        self._download.progress.connect(self._on_progress)
        self._download.finished_ok.connect(self._on_downloaded)
        self._download.failed.connect(self._on_failed)
        self._download.start()

    def _on_progress(self, done: int, total: int) -> None:
        if self._progress is None:
            return
        if total > 0:
            self._progress.setMaximum(total)
            self._progress.setValue(min(done, total))
        else:
            self._progress.setMaximum(0)

    def _on_downloaded(self, path: str) -> None:
        if self._progress is not None:
            self._progress.close()
        try:
            apply_update(Path(path))
        except Exception as exc:
            QMessageBox.warning(self.window, "Actualización", f"No se pudo instalar la actualización: {exc}")
            return
        from PyQt6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _on_failed(self, message: str) -> None:
        if self._progress is not None:
            self._progress.close()
        QMessageBox.warning(self.window, "Actualización", f"No se pudo descargar la actualización: {message}")

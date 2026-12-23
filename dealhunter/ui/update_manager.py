"""
Runs automatic updates in the background and shows the "Update ready" bar.

- Checks a few seconds after start-up, then whenever 24 hours have passed.
- Downloads and verifies the update in the background (never blocks the app).
- When ready: shows a bar with "Restart now" / "Later". If the user chooses
  Later (or ignores it), the update installs silently when the app is closed.
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta, timezone

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                               QWidget)

from .. import APP_VERSION
from ..services import updater
from ..services.app_context import AppContext

log = logging.getLogger(__name__)
CHECK_EVERY = timedelta(hours=24)


class UpdateManager(QObject):
    status_changed = Signal(str)
    update_ready = Signal(object)          # UpdateInfo
    _check_finished = Signal(object, object, bool)   # info, error message, manual

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.pending = None                # (UpdateInfo, installer path)
        self.busy = False
        self.status = "Not checked yet."
        self._check_finished.connect(self._on_finished)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._maybe_check)
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._install_on_quit)

    # ---------- scheduling ----------
    def start(self):
        if not updater.updates_configured():
            self._set_status("Automatic updates are not set up in this version.")
            return
        if not updater.is_installed_app():
            self._set_status("Automatic updates work in the installed app (installed with DealHunter-Setup.exe).")
            return
        QTimer.singleShot(8_000, self._maybe_check)
        self._timer.start(60 * 60 * 1000)          # look once an hour whether 24 h have passed

    def _maybe_check(self):
        if not self.ctx.settings.get("auto_update") or self.pending or self.busy:
            return
        last = self.ctx.settings.get("last_update_check") or ""
        try:
            if last and datetime.now(timezone.utc) - datetime.fromisoformat(last) < CHECK_EVERY:
                return
        except ValueError:
            pass
        self.check(manual=False)

    # ---------- checking & downloading ----------
    def check(self, manual: bool = True):
        if self.busy:
            return
        if self.pending:
            self.update_ready.emit(self.pending[0])
            return
        if not updater.updates_configured():
            self._set_status("Automatic updates are not set up in this version.")
            return
        self.busy = True
        self._set_status("Checking for updates…")
        threading.Thread(target=self._work, args=(manual,), daemon=True).start()

    def _work(self, manual: bool):
        info, error = None, None
        try:
            info = updater.check_for_update(APP_VERSION)
            if info is not None and updater.is_installed_app():
                self.status_changed.emit(f"Downloading version {info.version}…")
                path = updater.download_update(info)
                info = (info, path)
        except updater.UpdateError as exc:
            error = str(exc)
        except Exception as exc:          # never let an update problem crash the app
            log.exception("Update check failed")
            error = f"Update check failed: {exc}"
        self._check_finished.emit(info, error, manual)

    def _on_finished(self, result, error, manual: bool):
        self.busy = False
        if error is None:
            self.ctx.settings.set("last_update_check", datetime.now(timezone.utc).isoformat(timespec="seconds"))
        if error:
            log.warning(error)
            self._set_status(error)
            if manual:
                QMessageBox.warning(None, "Updates", error)
            return
        if result is None:
            self._set_status(f"You have the newest version ({APP_VERSION}). Last checked {datetime.now():%Y-%m-%d %H:%M}.")
            if manual:
                QMessageBox.information(None, "Updates", f"You have the newest version ({APP_VERSION}).")
            return
        if isinstance(result, tuple):
            info, path = result
            self.pending = (info, path)
            self._set_status(f"Version {info.version} is downloaded and ready to install.")
            self.update_ready.emit(info)
        else:   # running from source: tell, but don't install
            self._set_status(f"Version {result.version} is available. Get it from {result.page_url}")
            if manual:
                QMessageBox.information(None, "Updates", f"Version {result.version} is available:\n{result.page_url}")

    # ---------- installing ----------
    def install_now(self):
        if not self.pending:
            return
        info, path = self.pending
        try:
            updater.start_installer(path, relaunch=True)
        except OSError as exc:
            QMessageBox.warning(None, "Update", f"The update could not be started: {exc}")
            return
        self.pending = None
        QApplication.quit()

    def _install_on_quit(self):
        if self.pending:
            info, path = self.pending
            try:
                updater.start_installer(path, relaunch=False)
            except OSError:
                log.exception("Could not start installer on quit")
            self.pending = None

    def _set_status(self, text: str):
        self.status = text
        self.status_changed.emit(text)


class UpdateBar(QFrame):
    """The green bar shown at the top of the window when an update is ready."""

    def __init__(self, manager: UpdateManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.manager = manager
        self.info = None
        self.setStyleSheet("UpdateBar { background: #DCFCE7; border: 1px solid #16A34A; border-radius: 6px; }")
        row = QHBoxLayout(self)
        self.label = QLabel()
        row.addWidget(self.label, 1)
        notes = QPushButton("What's new")
        notes.clicked.connect(self._show_notes)
        restart = QPushButton("Restart now")
        restart.setStyleSheet("font-weight: bold;")
        restart.clicked.connect(manager.install_now)
        later = QPushButton("Later")
        later.clicked.connect(self.hide)
        for b in (notes, restart, later):
            row.addWidget(b)
        self.hide()
        manager.update_ready.connect(self._ready)

    def _ready(self, info):
        self.info = info
        self.label.setText(f"🎉 <b>Deal Hunter {info.version}</b> is ready. Restart to update now, "
                           f"or it will update by itself the next time you close the app.")
        self.show()

    def _show_notes(self):
        if not self.info:
            return
        box = QMessageBox(QMessageBox.Icon.Information, f"What's new in {self.info.version}",
                          self.info.notes.strip() or "No details were given for this version.")
        open_page = box.addButton("Open release page", QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Close)
        box.exec()
        if box.clickedButton() is open_page and self.info.page_url:
            QDesktopServices.openUrl(QUrl(self.info.page_url))

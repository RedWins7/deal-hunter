"""
The main window: a sidebar on the left (Deals, Search profiles, Settings)
and the selected page on the right.

Also handles things every page shares: toast messages, keyboard shortcuts,
remembering window size/layout, the first-run welcome and "What's new".
"""

from __future__ import annotations

import re

from PySide6.QtCore import QByteArray, QSize, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QMainWindow, QMessageBox, QStackedWidget, QTextBrowser, QVBoxLayout, QWidget)

from .. import APP_NAME, APP_VERSION, PHASE, paths
from ..services import starter_data
from ..services.app_context import AppContext
from . import icons, theme
from .common import DataBus, fit_to_screen
from .widgets import Toast, button, label

PAGES = [("deals", "Deals"), ("profiles", "Search profiles"), ("settings", "Settings")]


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.bus = DataBus()
        self.bus.changed.connect(ctx.invalidate)
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(960, 600)
        fit_to_screen(self, 1440, 900)

        from .update_manager import UpdateManager
        self.updates = UpdateManager(ctx, self)
        self._state_timer = QTimer(self)
        self._state_timer.setSingleShot(True)
        self._state_timer.setInterval(1500)
        self._state_timer.timeout.connect(self._save_state)
        self._build()
        self._restore_state()
        self._shortcuts()
        self._ready = True

    # ---------- building (also used to switch light/dark theme) ----------
    def _build(self, page_index: int = 0):
        from .dashboard import Dashboard
        from .products_tab import ProductsPage
        from .profiles import ProfilesPage
        from .settings_tab import SettingsPage
        from .update_manager import UpdateBar

        old = self.centralWidget()
        t = theme.current()
        root = QWidget()
        row = QHBoxLayout(root)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        # Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(232)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(0, 18, 0, 14)
        side.setSpacing(6)
        brand = QHBoxLayout()
        brand.setContentsMargins(20, 0, 16, 10)
        logo = QLabel()
        logo.setPixmap(icons.pixmap("deals", t.primary, 22))
        brand.addWidget(logo)
        name = QLabel(APP_NAME)
        name.setObjectName("AppName")
        brand.addWidget(name)
        brand.addStretch(1)
        side.addLayout(brand)
        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        self.nav.setIconSize(QSize(18, 18))
        self.nav.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.nav.setCursor(Qt.CursorShape.PointingHandCursor)
        for i, (key, title) in enumerate(PAGES):
            item = QListWidgetItem(icons.nav_icon(key, t.text_muted, t.primary_text), f"  {title}")
            item.setToolTip(f"{title}  (Ctrl+{i + 1})")
            item.setSizeHint(QSize(0, 42))
            self.nav.addItem(item)
        side.addWidget(self.nav, 1)
        version = label(f"Version {APP_VERSION} · {PHASE}", "caption")
        version.setContentsMargins(22, 0, 12, 0)
        side.addWidget(version)
        row.addWidget(sidebar)

        # Content
        content = QWidget()
        col = QVBoxLayout(content)
        col.setContentsMargins(28, 22, 28, 20)
        col.setSpacing(14)
        self.update_bar = UpdateBar(self.updates)
        col.addWidget(self.update_bar)
        self.stack = QStackedWidget()
        self.dashboard = Dashboard(self)
        self.profiles_page = ProfilesPage(self)
        self.products_page = ProductsPage(self)     # not in the menu: used for editing and price history
        self.products_page.hide()
        self.settings_page = SettingsPage(self)
        for page in (self.dashboard, self.profiles_page, self.settings_page):
            self.stack.addWidget(page)
        col.addWidget(self.stack, 1)
        row.addWidget(content, 1)

        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.setCentralWidget(root)
        self.toast = Toast(content)
        self.nav.setCurrentRow(page_index)
        if old is not None:
            old.deleteLater()

    def rebuild_for_theme(self):
        index = self.nav.currentRow()
        state = self._ui_state()
        self._save_state()
        self._build(index)
        self._apply_ui_state(state)
        self.updates.status_changed.emit(self.updates.status)

    # ---------- shared helpers for pages ----------
    def notify(self, text: str, action_text: str = "", callback=None):
        self.toast.show_message(text, action_text, callback)

    def go_to(self, key: str):
        self.nav.setCurrentRow([k for k, _ in PAGES].index(key))

    def changed(self):
        self.bus.changed.emit()

    def save_state_soon(self):
        """Remember filters/columns shortly after the user changes them."""
        if getattr(self, "dashboard", None) is not None and getattr(self, "_ready", False):
            self._state_timer.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "toast", None) is not None and self.toast.isVisible():
            self.toast.dismiss()

    # ---------- keyboard shortcuts ----------
    def _shortcuts(self):
        for i in range(len(PAGES)):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, activated=lambda i=i: self.nav.setCurrentRow(i))
        QShortcut(QKeySequence.StandardKey.Find, self, activated=self._focus_search)
        QShortcut(QKeySequence.StandardKey.New, self, activated=lambda: self.dashboard.start_search())
        QShortcut(QKeySequence(Qt.Key.Key_F5), self, activated=self.changed)

    def _focus_search(self):
        page = self.stack.currentWidget()
        search = getattr(page, "search", None)
        if search is not None:
            search.setFocus()
            search.selectAll()

    # ---------- remembering size and layout ----------
    def _ui_state(self) -> dict:
        state = dict(self.ctx.settings.get("ui_state") or {})
        state.update(self.dashboard.save_state())
        return state

    def _apply_ui_state(self, state: dict):
        self.dashboard.restore_state(state)

    def _save_state(self):
        state = self._ui_state()
        state["geometry"] = bytes(self.saveGeometry().toHex()).decode()
        state["page"] = self.nav.currentRow()
        self.ctx.settings.set("ui_state", state)

    def _restore_state(self):
        state = self.ctx.settings.get("ui_state") or {}
        if state.get("geometry"):
            self.restoreGeometry(QByteArray.fromHex(state["geometry"].encode()))
        self._apply_ui_state(state)

    def closeEvent(self, event):
        try:
            self.dashboard.runner.shutdown()
            self._save_state()
        finally:
            super().closeEvent(event)

    # ---------- first run & what's new ----------
    def first_run(self):
        if self.ctx.settings.get("first_run_done"):
            QTimer.singleShot(600, self._whats_new_if_updated)
            return
        self.ctx.settings.set("first_run_done", True)
        self.ctx.settings.set("last_seen_version", APP_VERSION)
        dialog = WelcomeDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            starter_data.add_example_profiles(self.ctx)
            starter_data.add_sample_data(self.ctx)
            self.changed()
            self.notify("Example profiles and practice data added. SAMPLE prices are made up.")

    def _whats_new_if_updated(self):
        last = self.ctx.settings.get("last_seen_version") or ""
        self.ctx.settings.set("last_seen_version", APP_VERSION)
        if last and last != APP_VERSION:
            self.notify(f"Deal Hunter was updated to version {APP_VERSION}.", "What's new", self.show_whats_new)

    def show_whats_new(self):
        WhatsNewDialog(self).exec()


class WelcomeDialog(QDialog):
    """First-run welcome: what the app does in three steps, and a one-click start."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Welcome to Deal Hunter")
        self.setMinimumWidth(520)
        t = theme.current()
        col = QVBoxLayout(self)
        col.setContentsMargins(28, 24, 28, 22)
        col.setSpacing(14)
        col.addWidget(label("Welcome to Deal Hunter", "title"))
        col.addWidget(label("Find real bargains on anything, and spot fake discounts.", "subtitle", wrap=True))
        steps = [
            ("profiles", "Say what you want", "e.g. “Cat food, 50% off or more”"),
            ("products", "Add prices you find", "From any store. Each check builds a history."),
            ("deals", "See the real deals", "A 0–100 score that catches fake “was” prices."),
        ]
        for icon_name, title, text in steps:
            row = QHBoxLayout()
            row.setSpacing(12)
            ic = QLabel()
            ic.setPixmap(icons.pixmap(icon_name, t.primary_text, 22))
            ic.setAlignment(Qt.AlignmentFlag.AlignTop)
            row.addWidget(ic)
            txt = QVBoxLayout()
            txt.setSpacing(0)
            txt.addWidget(label(title, "section"))
            txt.addWidget(label(text, "muted", wrap=True))
            row.addLayout(txt, 1)
            col.addLayout(row)
        col.addSpacing(4)
        col.addWidget(label("Practice data uses made-up prices, always marked SAMPLE.", "caption", wrap=True))
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(button("Start empty", slot=self.reject))
        start = button("Try it with examples", "primary", slot=self.accept)
        start.setDefault(True)
        buttons.addWidget(start)
        col.addLayout(buttons)


class WhatsNewDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("What's new")
        self.resize(560, 480)
        col = QVBoxLayout(self)
        col.setContentsMargins(24, 20, 24, 18)
        col.addWidget(label(f"What's new in Deal Hunter {APP_VERSION}", "title"))
        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setMarkdown(_changelog_markdown())
        col.addWidget(browser, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button("Close", "primary", slot=self.accept))
        col.addLayout(row)


def _changelog_markdown() -> str:
    path = paths.PROJECT_ROOT / "CHANGELOG.md"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return "Thanks for updating!"
    text = re.sub(r"^# .*\n", "", text)
    return text.strip()


_unused = (QApplication, QMessageBox)

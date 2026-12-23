"""The main window: four tabs (Deals, Search Profiles, My Products, Settings)."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QMainWindow, QMessageBox, QTabWidget, QVBoxLayout, QWidget

from .. import APP_NAME, APP_VERSION, PHASE
from ..services import starter_data
from ..services.app_context import AppContext
from .common import DataBus, fit_to_screen
from .dashboard import Dashboard
from .products_tab import ProductsTab
from .profiles import ProfilesTab
from .settings_tab import SettingsTab
from .update_manager import UpdateBar, UpdateManager


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.bus = DataBus()
        self.setWindowTitle(f"{APP_NAME}  ·  version {APP_VERSION}  ·  {PHASE}")
        fit_to_screen(self, 1400, 860)

        self.tabs = QTabWidget()
        self.dashboard = Dashboard(ctx, self.bus)
        self.profiles_tab = ProfilesTab(ctx, self.bus)
        self.products_tab = ProductsTab(ctx, self.bus)
        self.settings_tab = SettingsTab(ctx, self.bus)
        self.tabs.addTab(self.dashboard, "🔥 Deals")
        self.tabs.addTab(self.profiles_tab, "🎯 Search Profiles")
        self.tabs.addTab(self.products_tab, "📦 My Products")
        self.tabs.addTab(self.settings_tab, "⚙ Settings")
        # Automatic updates: green bar on top when a new version is ready
        self.updates = UpdateManager(ctx, self)
        self.update_bar = UpdateBar(self.updates)
        self.settings_tab.attach_updates(self.updates)
        central = QWidget()
        column = QVBoxLayout(central)
        column.setContentsMargins(6, 6, 6, 0)
        column.addWidget(self.update_bar)
        column.addWidget(self.tabs)
        self.setCentralWidget(central)

        status = QLabel("Phase 1: no online retailers are connected yet. Prices shown are your own manual "
                        "entries or clearly marked SAMPLE data.")
        self.statusBar().addWidget(status)

    def first_run(self):
        """On the very first start, offer example profiles and sample data."""
        if self.ctx.settings.get("first_run_done"):
            return
        self.ctx.settings.set("first_run_done", True)
        answer = QMessageBox.question(
            self, "Welcome to Deal Hunter",
            "Welcome! Would you like to add:\n\n"
            "•  3 example search profiles (Cat Food, Electronics, Household), and\n"
            "•  SAMPLE products to practice with?\n\n"
            "Sample prices are made up and always labelled SAMPLE. "
            "You can remove them any time in Settings.")
        if answer == QMessageBox.StandardButton.Yes:
            starter_data.add_example_profiles(self.ctx)
            starter_data.add_sample_data(self.ctx)
            self.bus.changed.emit()

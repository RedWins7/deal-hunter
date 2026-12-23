"""Settings: currency, display units, custom units, retailers, sample data, data folder."""

from __future__ import annotations

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea,
                               QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import APP_VERSION, PHASE, paths
from ..core.units import family_label
from ..retailers.base import STATUS_MANUAL, STATUS_TESTED
from ..services import starter_data
from ..services.app_context import AppContext
from .common import DataBus, hint

NEW_FAMILY = "(its own new kind of unit)"


class SettingsTab(QWidget):
    def __init__(self, ctx: AppContext, bus: DataBus, parent=None):
        super().__init__(parent)
        self.ctx, self.bus = ctx, bus
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)
        body = QWidget()
        layout = QVBoxLayout(body)
        scroll.setWidget(body)

        # --- General ---
        box = QGroupBox("General")
        form = QFormLayout(box)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
        self.currency = QLineEdit()
        self.currency.setMaxLength(3)
        self.currency.setMaximumWidth(60)
        self.notify_score = QSpinBox()
        self.notify_score.setRange(0, 100)
        form.addRow("Currency symbol", self.currency)
        form.addRow("Default notification score", self.notify_score)
        form.addRow("", hint("New profiles start with this notification threshold (notifications arrive in Phase 3)."))
        self.display = {}
        for family in ("mass", "volume", "data"):
            combo = QComboBox()
            for u in ctx.catalog.units_in_family(family):
                combo.addItem(f"per {u.key}", u.key)
            self.display[family] = combo
            form.addRow(f"Show {family_label(family).lower()} prices", combo)
        save = QPushButton("💾 Save settings")
        save.clicked.connect(self.save)
        form.addRow("", save)
        layout.addWidget(box)

        # --- Custom units ---
        box = QGroupBox("Custom units")
        v = QVBoxLayout(box)
        v.addWidget(hint("Add a unit Deal Hunter doesn't know, e.g. 'scoop' (its own kind) or "
                         "'stick' = 4 oz (so it compares with weights). Plurals ('scoops') are recognized too."))
        self.units_table = QTableWidget(0, 2)
        self.units_table.setHorizontalHeaderLabels(["Unit", "Meaning"])
        self.units_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.units_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.units_table.setMaximumHeight(110)
        self.units_table.verticalHeader().setVisible(False)
        v.addWidget(self.units_table)
        row = QHBoxLayout()
        self.unit_name = QLineEdit()
        self.unit_name.setPlaceholderText("unit name, e.g. scoop")
        self.unit_factor = QDoubleSpinBox()
        self.unit_factor.setRange(0.0001, 1_000_000)
        self.unit_factor.setDecimals(4)
        self.unit_factor.setValue(1)
        self.unit_base = QComboBox()
        row.addWidget(self.unit_name)
        row.addWidget(QLabel("1 of it ="))
        row.addWidget(self.unit_factor)
        row.addWidget(self.unit_base)
        add = QPushButton("Add unit")
        add.clicked.connect(self.add_unit)
        remove = QPushButton("Remove selected")
        remove.clicked.connect(self.remove_unit)
        row.addWidget(add)
        row.addWidget(remove)
        v.addLayout(row)
        layout.addWidget(box)

        # --- Retailers ---
        box = QGroupBox("Retailers")
        v = QVBoxLayout(box)
        v.addWidget(hint("Each retailer is a separate plug-in. Only retailers with a permitted access method "
                         "(official API or feed) will be added. Nothing is scraped and no security is bypassed."))
        self.retailer_table = QTableWidget(0, 3)
        self.retailer_table.setHorizontalHeaderLabels(["Retailer", "Status", "How it gets prices"])
        self.retailer_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.retailer_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.retailer_table.setMaximumHeight(110)
        self.retailer_table.verticalHeader().setVisible(False)
        v.addWidget(self.retailer_table)
        v.addWidget(hint("Phase 2 adds the first real retailer (candidates: Best Buy, eBay, Kroger)."))
        layout.addWidget(box)

        # --- Sample data ---
        box = QGroupBox("Sample data (for practice)")
        v = QVBoxLayout(box)
        v.addWidget(hint("Sample products use made-up prices, made-up store names and example.com links. "
                         "They are always labelled SAMPLE in orange. Remove them whenever you like; "
                         "your own entries are never touched."))
        self.sample_status = QLabel()
        v.addWidget(self.sample_status)
        row = QHBoxLayout()
        load = QPushButton("Load sample data")
        load.clicked.connect(self.load_samples)
        drop = QPushButton("Remove all sample data")
        drop.clicked.connect(self.remove_samples)
        examples = QPushButton("Add example profiles")
        examples.clicked.connect(self.add_examples)
        row.addWidget(load)
        row.addWidget(drop)
        row.addWidget(examples)
        row.addStretch()
        v.addLayout(row)
        layout.addWidget(box)

        # --- Updates ---
        box = QGroupBox("Updates")
        v = QVBoxLayout(box)
        self.auto_update = QCheckBox("Update Deal Hunter automatically (recommended)")
        self.auto_update.toggled.connect(lambda on: self.ctx.settings.set("auto_update", bool(on)))
        v.addWidget(self.auto_update)
        v.addWidget(hint("New versions are downloaded in the background from the official Deal Hunter page on "
                         "GitHub and checked for damage before installing. You'll never be interrupted: a "
                         "green bar offers 'Restart now', otherwise the update installs when you close the app. "
                         "Your data is never touched."))
        row = QHBoxLayout()
        self.update_status = QLabel("Not checked yet.")
        self.update_status.setWordWrap(True)
        self.check_updates = QPushButton("Check for updates now")
        row.addWidget(self.update_status, 1)
        row.addWidget(self.check_updates)
        v.addLayout(row)
        layout.addWidget(box)

        # --- Optional modules & data ---
        box = QGroupBox("Optional modules and data")
        form = QFormLayout(box)
        self.inventory = QCheckBox("Inventory tracking (coming in Phase 5)")
        self.inventory.setEnabled(False)
        form.addRow(self.inventory)
        folder_row = QHBoxLayout()
        folder_row.addWidget(QLabel(str(paths.DATA_DIR)))
        open_btn = QPushButton("Open data folder")
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.DATA_DIR))))
        folder_row.addWidget(open_btn)
        folder_row.addStretch()
        form.addRow("Your data is stored in", folder_row)
        form.addRow("", hint("To back up everything, copy the file deal_hunter.db from this folder."))
        form.addRow("Version", QLabel(f"{APP_VERSION} ({PHASE})"))
        layout.addWidget(box)
        layout.addStretch()

        bus.changed.connect(self.refresh)
        self.refresh()

    def attach_updates(self, manager) -> None:
        self.update_status.setText(manager.status)
        manager.status_changed.connect(self.update_status.setText)
        self.check_updates.clicked.connect(lambda: manager.check(manual=True))

    def refresh(self):
        s = self.ctx.settings
        self.auto_update.blockSignals(True)
        self.auto_update.setChecked(bool(s.get("auto_update")))
        self.auto_update.blockSignals(False)
        self.currency.setText(self.ctx.currency)
        self.notify_score.setValue(int(s.get("notify_min_score") or 85))
        for family, combo in self.display.items():
            idx = combo.findData(self.ctx.catalog.display_units.get(family))
            combo.setCurrentIndex(max(0, idx))
        # custom units
        custom = s.get("custom_units") or []
        self.units_table.setRowCount(len(custom))
        for r, cu in enumerate(custom):
            meaning = (f"1 {cu['name']} = {float(cu['factor']):g} {cu['per_unit']}" if cu.get("per_unit")
                       else "Its own kind of unit (compared only with itself)")
            self.units_table.setItem(r, 0, QTableWidgetItem(cu["name"]))
            self.units_table.setItem(r, 1, QTableWidgetItem(meaning))
        self.unit_base.clear()
        self.unit_base.addItem(NEW_FAMILY, None)
        for u in self.ctx.catalog.units.values():
            if not u.family.startswith(("count:", "custom:")) and not u.custom:
                self.unit_base.addItem(u.key, u.key)
        # retailers
        rows = [(c.name, c.status, c.access_method) for c in self.ctx.connectors]
        rows += [(err.split(":")[0], "failed to load", err) for err in self.ctx.connector_errors]
        self.retailer_table.setRowCount(len(rows))
        labels = {STATUS_MANUAL: "✅ Works (manual)", STATUS_TESTED: "✅ Tested", "untested": "⚠ Untested"}
        for r, (name, status, how) in enumerate(rows):
            self.retailer_table.setItem(r, 0, QTableWidgetItem(name))
            self.retailer_table.setItem(r, 1, QTableWidgetItem(labels.get(status, f"❌ {status}")))
            self.retailer_table.setItem(r, 2, QTableWidgetItem(how))
        n = self.ctx.products.count_by_source("sample")
        self.sample_status.setText(f"<b>{n}</b> sample products loaded." if n else "No sample data loaded.")

    def save(self):
        currency = self.currency.text().strip() or "$"
        self.ctx.settings.set("currency", currency)
        self.ctx.settings.set("notify_min_score", self.notify_score.value())
        self.ctx.settings.set("display_units", {f: c.currentData() for f, c in self.display.items()})
        self.ctx.reload_units()
        self.bus.changed.emit()
        QMessageBox.information(self, "Saved", "Settings saved. (A new currency symbol fully applies to "
                                "price boxes after you restart the app.)")

    def add_unit(self):
        name = self.unit_name.text().strip()
        per_unit = self.unit_base.currentData()
        try:
            self.ctx.catalog.add_custom(name, per_unit=per_unit, factor=self.unit_factor.value())
        except ValueError as exc:
            QMessageBox.warning(self, "Can't add unit", str(exc))
            return
        custom = self.ctx.settings.get("custom_units") or []
        custom.append({"name": name, "per_unit": per_unit, "factor": self.unit_factor.value()})
        self.ctx.settings.set("custom_units", custom)
        self.ctx.reload_units()
        self.unit_name.clear()
        self.unit_factor.setValue(1)
        self.bus.changed.emit()

    def remove_unit(self):
        row = self.units_table.currentRow()
        custom = self.ctx.settings.get("custom_units") or []
        if 0 <= row < len(custom):
            del custom[row]
            self.ctx.settings.set("custom_units", custom)
            self.ctx.reload_units()
            self.bus.changed.emit()

    def load_samples(self):
        added = starter_data.add_sample_data(self.ctx)
        self.bus.changed.emit()
        QMessageBox.information(self, "Sample data", f"Added {added} sample products." if added
                                else "Sample data is already loaded.")

    def remove_samples(self):
        if QMessageBox.question(self, "Remove sample data", "Remove all SAMPLE products and their prices? "
                                "Your own products are not affected.") == QMessageBox.StandardButton.Yes:
            removed = starter_data.remove_sample_data(self.ctx)
            self.bus.changed.emit()
            QMessageBox.information(self, "Sample data", f"Removed {removed} sample products.")

    def add_examples(self):
        added = starter_data.add_example_profiles(self.ctx)
        self.bus.changed.emit()
        QMessageBox.information(self, "Example profiles", f"Added {added} example profiles." if added
                                else "The example profiles already exist.")

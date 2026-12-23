"""
Search Profiles: the list of profiles and the editor for one profile.
Users can create any category here; nothing is built into the code.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGridLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QScrollArea, QSpinBox, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from ..core.models import CONDITIONS, SearchProfile
from ..core.units import family_label
from ..services.app_context import AppContext
from .common import (DataBus, fit_to_screen, hint, join_list, money_spin, set_spin_optional, split_list,
                     spin_value_or_none)

DISCOUNT_CHOICES = [("No minimum", 0), ("10% or more", 10), ("25% or more", 25), ("50% or more", 50),
                    ("70% or more", 70), ("90% or more", 90), ("Custom", -1)]


class ProfileDialog(QDialog):
    def __init__(self, ctx: AppContext, profile: SearchProfile | None = None, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.profile = profile or SearchProfile(name="")
        self.setWindowTitle("Edit search profile" if profile else "New search profile")
        fit_to_screen(self, 660, 760)
        cur = ctx.currency
        p = self.profile

        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        layout = QVBoxLayout(body)
        scroll.setWidget(body)
        outer.addWidget(scroll)

        # --- Basics ---
        box = QGroupBox("1. Name")
        form = QFormLayout(box)
        self.name = QLineEdit(p.name)
        self.name.setPlaceholderText("e.g. Cat Food, Monitors, Cleaning Supplies")
        self.active = QCheckBox("Active (this profile is used)")
        self.active.setChecked(p.active)
        form.addRow("Profile name *", self.name)
        form.addRow("", self.active)
        layout.addWidget(box)

        # --- What to look for ---
        box = QGroupBox("2. What to look for")
        form = QFormLayout(box)
        form.addRow(hint("Separate several entries with commas. Leave a box empty for 'no restriction'. "
                         "A product matches if its name, brand or category contains ANY keyword, "
                         "or its category is one of the categories listed."))
        self.keywords = QLineEdit(join_list(p.keywords))
        self.keywords.setPlaceholderText("cat food, Friskies, Fancy Feast")
        self.categories = QLineEdit(join_list(p.categories))
        self.categories.setPlaceholderText("Pet Supplies")
        self.preferred = QLineEdit(join_list(p.preferred_brands))
        self.only_preferred = QCheckBox("Only show preferred brands")
        self.only_preferred.setChecked(p.only_preferred_brands)
        self.excluded = QLineEdit(join_list(p.excluded_brands))
        self.retailers = QLineEdit(join_list(p.retailers))
        self.retailers.setPlaceholderText("leave empty for all stores")
        form.addRow("Search keywords", self.keywords)
        form.addRow("Categories", self.categories)
        form.addRow("Preferred brands", self.preferred)
        form.addRow("", self.only_preferred)
        form.addRow("Excluded brands", self.excluded)
        form.addRow("Stores / retailers", self.retailers)
        cond_row = QHBoxLayout()
        self.conditions = {}
        for c in CONDITIONS:
            cb = QCheckBox(c)
            cb.setChecked(not p.conditions or c in p.conditions)
            self.conditions[c] = cb
            cond_row.addWidget(cb)
        form.addRow("Allowed conditions", cond_row)
        layout.addWidget(box)

        # --- Price rules ---
        box = QGroupBox("3. What counts as a deal")
        form = QFormLayout(box)
        disc_row = QHBoxLayout()
        self.discount = QComboBox()
        for label, value in DISCOUNT_CHOICES:
            self.discount.addItem(label, value)
        self.custom_discount = QSpinBox()
        self.custom_discount.setRange(1, 100)
        self.custom_discount.setSuffix("%")
        preset = self.discount.findData(int(p.min_discount_pct)) if p.min_discount_pct == int(p.min_discount_pct) else -1
        if preset >= 0:
            self.discount.setCurrentIndex(preset)
        else:
            self.discount.setCurrentIndex(self.discount.findData(-1))
            self.custom_discount.setValue(int(p.min_discount_pct))
        self.discount.currentIndexChanged.connect(
            lambda: self.custom_discount.setVisible(self.discount.currentData() == -1))
        self.custom_discount.setVisible(self.discount.currentData() == -1)
        disc_row.addWidget(self.discount)
        disc_row.addWidget(self.custom_discount)
        disc_row.addStretch()
        self.basis = QComboBox()
        self.basis.addItem("Checked against price history (recommended)", "verified")
        self.basis.addItem("As the store advertises it", "claimed")
        self.basis.setCurrentIndex(max(0, self.basis.findData(p.discount_basis)))
        self.max_price = money_spin(currency=cur)
        set_spin_optional(self.max_price, p.max_price)
        unit_row = QHBoxLayout()
        self.max_unit = money_spin(currency=cur)
        self.max_unit.setDecimals(3)
        self.max_unit.setSingleStep(0.05)
        set_spin_optional(self.max_unit, p.max_unit_price)
        self.unit = QComboBox()
        self.unit.addItem("(choose a unit)", None)
        for family in ctx.catalog.families():
            for u in ctx.catalog.units_in_family(family):
                self.unit.addItem(f"per {u.key}  ({family_label(family)})", u.key)
        idx = self.unit.findData(p.unit_price_unit)
        self.unit.setCurrentIndex(idx if idx >= 0 else 0)
        unit_row.addWidget(self.max_unit)
        unit_row.addWidget(self.unit)
        self.include_unknown = QCheckBox("Also include products whose unit price can't be calculated")
        self.include_unknown.setChecked(p.include_unknown_unit_price)
        self.max_ship = money_spin(no_limit_text="No limit", currency=cur)
        set_spin_optional(self.max_ship, p.max_shipping)
        self.free_ship = QCheckBox("Free shipping only")
        self.free_ship.setChecked(p.free_shipping_only)
        self.min_score = QSpinBox()
        self.min_score.setRange(0, 100)
        self.min_score.setValue(p.min_deal_score)
        self.at_low = QCheckBox("Only when at the lowest price seen")
        self.at_low.setChecked(p.only_at_historical_low)
        form.addRow("Minimum discount", disc_row)
        form.addRow("Discount measured", self.basis)
        form.addRow("Maximum price", self.max_price)
        form.addRow("", hint("Total price including shipping, minus coupons. Use this alone (with 'No minimum' "
                             "discount) to find everything under a certain price."))
        form.addRow("Maximum unit price", unit_row)
        form.addRow("", self.include_unknown)
        form.addRow("Maximum shipping", self.max_ship)
        form.addRow("", self.free_ship)
        form.addRow("Minimum deal score", self.min_score)
        form.addRow("", self.at_low)
        layout.addWidget(box)

        # --- Notifications & schedule ---
        box = QGroupBox("4. Notifications and search frequency")
        grid = QGridLayout(box)
        self.notify = QCheckBox("Send Windows notifications for this profile")
        self.notify.setChecked(p.notify_enabled)
        self.notify_score = QSpinBox()
        self.notify_score.setRange(0, 100)
        self.notify_score.setValue(p.notify_min_score)
        self.notify_score.setPrefix("when score ≥ ")
        self.interval = QComboBox()
        for label, minutes in [("Every 30 minutes", 30), ("Every hour", 60), ("Every 3 hours", 180),
                               ("Every 6 hours", 360), ("Every 12 hours", 720), ("Once a day", 1440)]:
            self.interval.addItem(label, minutes)
        idx = self.interval.findData(p.check_interval_minutes)
        self.interval.setCurrentIndex(idx if idx >= 0 else 3)
        grid.addWidget(self.notify, 0, 0)
        grid.addWidget(self.notify_score, 0, 1)
        grid.addWidget(QLabel("Check for new deals:"), 1, 0)
        grid.addWidget(self.interval, 1, 1)
        grid.addWidget(hint("Saved now. Automatic searching and notifications start working in Phase 3. "
                            "The app will never check a store faster than that store allows."), 2, 0, 1, 2)
        layout.addWidget(box)
        layout.addStretch()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)

    def _save(self):
        name = self.name.text().strip()
        if not name:
            QMessageBox.warning(self, "Missing name", "Please give the profile a name.")
            return
        others = [x for x in self.ctx.profiles.list() if x.name.lower() == name.lower() and x.id != self.profile.id]
        if others:
            QMessageBox.warning(self, "Name in use", f"There is already a profile called '{name}'.")
            return
        max_unit = spin_value_or_none(self.max_unit)
        unit = self.unit.currentData()
        if max_unit is not None and not unit:
            QMessageBox.warning(self, "Choose a unit", "You set a maximum unit price. Please choose the unit "
                                "(for example 'per lb').")
            return
        disc = self.discount.currentData()
        p = self.profile
        p.name, p.active = name, self.active.isChecked()
        p.keywords, p.categories = split_list(self.keywords.text()), split_list(self.categories.text())
        p.preferred_brands, p.only_preferred_brands = split_list(self.preferred.text()), self.only_preferred.isChecked()
        p.excluded_brands, p.retailers = split_list(self.excluded.text()), split_list(self.retailers.text())
        chosen = [c for c, cb in self.conditions.items() if cb.isChecked()]
        p.conditions = [] if len(chosen) == len(CONDITIONS) else chosen
        p.min_discount_pct = float(self.custom_discount.value() if disc == -1 else disc)
        p.discount_basis = self.basis.currentData()
        p.max_price = spin_value_or_none(self.max_price)
        p.max_unit_price, p.unit_price_unit = max_unit, unit
        p.include_unknown_unit_price = self.include_unknown.isChecked()
        p.max_shipping, p.free_shipping_only = spin_value_or_none(self.max_ship), self.free_ship.isChecked()
        p.min_deal_score, p.only_at_historical_low = self.min_score.value(), self.at_low.isChecked()
        p.notify_enabled, p.notify_min_score = self.notify.isChecked(), self.notify_score.value()
        p.check_interval_minutes = self.interval.currentData()
        self.ctx.profiles.save(p)
        self.accept()


class ProfilesTab(QWidget):
    HEADERS = ["Active", "Profile", "Keywords", "Categories", "Rules", "Matching deals"]

    def __init__(self, ctx: AppContext, bus: DataBus, parent=None):
        super().__init__(parent)
        self.ctx, self.bus = ctx, bus
        layout = QVBoxLayout(self)
        layout.addWidget(hint("A search profile describes what you want and what counts as a deal. You can make as "
                              "many as you like, for any kind of product. Tick 'Active' to use a profile."))
        buttons = QHBoxLayout()
        actions = [("➕ New profile", self.new), ("✏ Edit", self.edit), ("⧉ Duplicate", self.duplicate),
                   ("⏯ Activate / deactivate", self.toggle), ("🗑 Delete", self.delete)]
        for label, slot in actions:
            b = QPushButton(label)
            b.clicked.connect(slot)
            buttons.addWidget(b)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.doubleClicked.connect(self.edit)
        self.table.itemChanged.connect(self._active_clicked)
        layout.addWidget(self.table)
        bus.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.profiles = self.ctx.profiles.list()
        deals = self.ctx.evaluate_deals()
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.profiles))
        for r, p in enumerate(self.profiles):
            active = QTableWidgetItem("Active" if p.active else "Off")
            active.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            active.setCheckState(Qt.CheckState.Checked if p.active else Qt.CheckState.Unchecked)
            matches = sum(1 for d in deals if p.id in d.matching_profiles)
            name = QTableWidgetItem(p.name)
            font = name.font()
            font.setBold(True)
            name.setFont(font)
            count = QTableWidgetItem(str(matches))
            count.setFont(font)
            count.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            items = [active, name, QTableWidgetItem(join_list(p.keywords) or "(any)"),
                     QTableWidgetItem(join_list(p.categories) or "(any)"),
                     QTableWidgetItem(p.summary(self.ctx.currency)), count]
            for c, item in enumerate(items):
                self.table.setItem(r, c, item)
        self.table.blockSignals(False)

    def _selected(self) -> SearchProfile | None:
        row = self.table.currentRow()
        if 0 <= row < len(self.profiles):
            return self.profiles[row]
        QMessageBox.information(self, "Choose a profile", "Click a profile in the list first.")
        return None

    def _active_clicked(self, item: QTableWidgetItem):
        if item.column() == 0:
            p = self.profiles[item.row()]
            self.ctx.profiles.set_active(p.id, item.checkState() == Qt.CheckState.Checked)
            self.bus.changed.emit()

    def new(self):
        if ProfileDialog(self.ctx, None, self).exec():
            self.bus.changed.emit()

    def edit(self, *_):
        p = self._selected()
        if p and ProfileDialog(self.ctx, p, self).exec():
            self.bus.changed.emit()

    def duplicate(self):
        p = self._selected()
        if p:
            self.ctx.profiles.duplicate(p.id)
            self.bus.changed.emit()

    def toggle(self):
        p = self._selected()
        if p:
            self.ctx.profiles.set_active(p.id, not p.active)
            self.bus.changed.emit()

    def delete(self):
        p = self._selected()
        if p and QMessageBox.question(self, "Delete profile",
                                      f"Delete the profile '{p.name}'? Your products and prices are kept.") \
                == QMessageBox.StandardButton.Yes:
            self.ctx.profiles.delete(p.id)
            self.bus.changed.emit()

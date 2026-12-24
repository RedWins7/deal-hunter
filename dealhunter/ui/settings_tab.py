"""
Settings, grouped into cards. Every change saves immediately (no Save button to
forget) and is confirmed with a short message at the bottom of the window.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from .. import APP_VERSION, PHASE, paths
from ..core.units import family_label
from ..retailers.base import STATUS_TESTED
from ..services import starter_data, store_links
from . import theme
from .widgets import FlowLayout, Card, ChipGroup, PageHeader, ToggleSwitch, button, label

NEW_FAMILY = "Its own kind"


def _section(title: str, subtitle: str = "") -> Card:
    card = Card(padding=20, spacing=12)
    card.body.addWidget(label(title, "section"))
    if subtitle:
        card.body.addWidget(label(subtitle, "caption", wrap=True))
    return card


def _form() -> QFormLayout:
    form = QFormLayout()
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    form.setHorizontalSpacing(24)
    form.setVerticalSpacing(10)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
    return form


def _switch_row(text: str, caption: str, switch: ToggleSwitch) -> QHBoxLayout:
    row = QHBoxLayout()
    v = QVBoxLayout()
    v.setSpacing(2)
    v.addWidget(label(text, None))
    if caption:
        v.addWidget(label(caption, "caption", wrap=True))
    row.addLayout(v, 1)
    row.addWidget(switch, 0, Qt.AlignmentFlag.AlignVCenter)
    return row


class SettingsPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.ctx = window.ctx
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(16)
        outer.addWidget(PageHeader("Settings", "Changes save automatically."))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll, 1)
        host = QWidget()
        center = QHBoxLayout(host)
        center.setContentsMargins(0, 0, 6, 0)
        column = QWidget()
        column.setMaximumWidth(780)
        col = QVBoxLayout(column)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(14)
        center.addWidget(column, 1)
        center.addStretch(0)
        scroll.setWidget(host)

        # --- Appearance ---
        card = _section("Appearance")
        row = QHBoxLayout()
        row.addWidget(label("Theme", None), 1)
        self.theme_chips = ChipGroup([("Match Windows", "system"), ("Light", "light"), ("Dark", "dark")])
        self.theme_chips.set_value(self.ctx.settings.get("theme") or "system")
        self.theme_chips.changed.connect(self._theme_changed)
        row.addWidget(self.theme_chips)
        card.body.addLayout(row)
        col.addWidget(card)

        # --- Prices and units ---
        card = _section("Prices and units")
        form = _form()
        self.currency = QLineEdit()
        self.currency.setMaxLength(3)
        self.currency.setFixedWidth(70)
        self.currency.setToolTip("The symbol shown before prices, e.g. $, €, £")
        self.currency.editingFinished.connect(self._save_currency)
        form.addRow("Currency symbol", self.currency)
        self.display = {}
        for family in ("mass", "volume", "data"):
            combo = QComboBox()
            for u in self.ctx.catalog.units_in_family(family):
                combo.addItem(f"per {u.key}", u.key)
            combo.setMinimumWidth(140)
            combo.activated.connect(self._save_units)
            self.display[family] = combo
            form.addRow(f"{family_label(family)} prices", combo)
        card.body.addLayout(form)
        col.addWidget(card)

        # --- Custom units ---
        card = _section("Your own units", "For sizes Deal Hunter doesn't know, like “scoop” or “stick = 4 oz”.")
        self.units_list = QListWidget()
        self.units_list.setMaximumHeight(130)
        self.units_list.setAccessibleName("Your own units")
        card.body.addWidget(self.units_list)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.unit_name = QLineEdit()
        self.unit_name.setPlaceholderText("Unit name, e.g. scoop")
        self.unit_factor = QDoubleSpinBox()
        self.unit_factor.setRange(0.0001, 1_000_000)
        self.unit_factor.setDecimals(4)
        self.unit_factor.setValue(1)
        self.unit_factor.setPrefix("1 = ")
        self.unit_base = QComboBox()
        self.unit_base.setToolTip("“Its own kind” is only compared with itself. Pick a unit (e.g. oz) to "
                                  "compare with ordinary sizes.")
        self.unit_error = label("", "error")
        self.unit_error.hide()
        row.addWidget(self.unit_name, 2)
        row.addWidget(self.unit_factor, 1)
        row.addWidget(self.unit_base, 1)
        row.addWidget(button("Add", None, "plus", slot=self.add_unit))
        self.remove_unit_btn = button("Remove", "danger", slot=self.remove_unit)
        self.remove_unit_btn.setEnabled(False)
        self.units_list.itemSelectionChanged.connect(
            lambda: self.remove_unit_btn.setEnabled(bool(self.units_list.selectedItems())))
        row.addWidget(self.remove_unit_btn)
        card.body.addLayout(row)
        card.body.addWidget(self.unit_error)
        self.unit_name.textChanged.connect(lambda: self.unit_error.hide())
        self.unit_base.currentIndexChanged.connect(
            lambda: self.unit_factor.setVisible(self.unit_base.currentData() is not None))
        col.addWidget(card)

        # --- Updates ---
        card = _section("Updates")
        self.auto_update = ToggleSwitch(bool(self.ctx.settings.get("auto_update")), "Automatic updates")
        self.auto_update.toggled.connect(self._auto_update_changed)
        card.body.addLayout(_switch_row("Update automatically", "Downloads in the background and installs when "
                                        "you close the app. Your data is never touched.", self.auto_update))
        row = QHBoxLayout()
        self.update_status = label("", "caption", wrap=True)
        row.addWidget(self.update_status, 1)
        self.check_updates = button("Check now", None, "refresh")
        row.addWidget(self.check_updates)
        row.addWidget(button("What's new", "ghost", slot=lambda: self.window.show_whats_new()))
        card.body.addLayout(row)
        col.addWidget(card)

        # --- Practice data ---
        card = _section("Practice data", "Made-up products and prices to try the app. Always marked SAMPLE.")
        row = QHBoxLayout()
        row.setSpacing(8)
        self.sample_status = label("", "muted")
        row.addWidget(self.sample_status, 1)
        self.load_btn = button("Add practice data", slot=self.load_samples)
        self.drop_btn = button("Remove practice data", "danger", slot=self.remove_samples)
        row.addWidget(self.load_btn)
        row.addWidget(self.drop_btn)
        row.addWidget(button("Add example profiles", "ghost", slot=self.add_examples))
        card.body.addLayout(row)
        col.addWidget(card)

        # --- Stores ---
        card = _section("Stores the app searches", "Searched when you click Search for deals.")
        card.setToolTip("Only sites that allow apps to search them. Deal Hunter reads each site's rules "
                        "first and never gets around a block.")
        self.retailer_rows = QVBoxLayout()
        self.retailer_rows.setSpacing(8)
        card.body.addLayout(self.retailer_rows)
        col.addWidget(card)

        card = _section("Stores to open in your browser", "For stores that don't allow apps to search them.")
        card.setToolTip("Open in browser opens these stores' own search pages. "
                        "The app doesn't read anything from them.")
        host = QWidget()
        flow = FlowLayout(host, 14)
        chosen = {st.id for st in store_links.chosen(self.ctx.settings)}
        self._store_boxes = {}
        for st in store_links.STORES:
            cb = QCheckBox(st.name)
            cb.setChecked(st.id in chosen)
            cb.toggled.connect(self._save_browser_stores)
            self._store_boxes[st.id] = cb
            flow.addWidget(cb)
        card.body.addWidget(host)
        col.addWidget(card)

        # --- Your data ---
        card = _section("Your data")
        row = QHBoxLayout()
        path = label(str(paths.DATA_DIR), "muted", wrap=True)
        path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        path.setToolTip("To back up everything, copy deal_hunter.db from this folder.")
        row.addWidget(path, 1)
        row.addWidget(button("Open folder", slot=lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(paths.DATA_DIR)))))
        card.body.addLayout(row)
        card.body.addWidget(label(f"Deal Hunter {APP_VERSION} · {PHASE} · Keyboard: Ctrl+1–3 switch pages, "
                                  "Ctrl+F filter deals, Ctrl+N search for deals", "caption", wrap=True))
        col.addWidget(card)
        col.addStretch(1)

        window.bus.changed.connect(self.refresh)
        self.attach_updates(window.updates)
        self.refresh()

    # ---------- updates ----------
    def attach_updates(self, manager) -> None:
        self.update_status.setText(manager.status)
        manager.status_changed.connect(self.update_status.setText)
        self.check_updates.clicked.connect(lambda: manager.check(manual=True))

    def _auto_update_changed(self, on: bool):
        self.ctx.settings.set("auto_update", bool(on))
        self.window.notify("Automatic updates on." if on else "Automatic updates off. You can still check here.")

    # ---------- theme ----------
    def _theme_changed(self, mode: str):
        from PySide6.QtWidgets import QApplication
        self.ctx.settings.set("theme", mode)
        theme.apply(QApplication.instance(), mode)
        self.window.rebuild_for_theme()
        self.window.go_to("settings")
        self.window.notify("Theme changed.")

    # ---------- refresh ----------
    def refresh(self):
        s = self.ctx.settings
        self.currency.setText(self.ctx.currency)
        for family, combo in self.display.items():
            idx = combo.findData(self.ctx.catalog.display_units.get(family))
            combo.setCurrentIndex(max(0, idx))
        custom = s.get("custom_units") or []
        self.units_list.clear()
        for cu in custom:
            meaning = (f"1 {cu['name']} = {float(cu['factor']):g} {cu['per_unit']}" if cu.get("per_unit")
                       else f"{cu['name']}  ·  its own kind")
            QListWidgetItem(meaning, self.units_list)
        self.units_list.setVisible(bool(custom))
        self.remove_unit_btn.setVisible(bool(custom))
        self.units_list.setFixedHeight(min(130, 12 + 34 * max(1, len(custom))))
        self.unit_base.clear()
        self.unit_base.addItem(NEW_FAMILY, None)
        for u in self.ctx.catalog.units.values():
            if not u.family.startswith(("count:", "custom:")) and not u.custom:
                self.unit_base.addItem(u.key, u.key)
        self.unit_factor.setVisible(self.unit_base.currentData() is not None)

        while self.retailer_rows.count():
            item = self.retailer_rows.takeAt(0)
            if item.layout():
                while item.layout().count():
                    w = item.layout().takeAt(0).widget()
                    if w:
                        w.deleteLater()
        t = theme.current()
        off = set(self.ctx.settings.get("disabled_sources") or [])
        rows = [(c.id, c.name, c.status, c.access_method) for c in self.ctx.connectors if c.searches]
        rows += [("", err.split(":")[0], "failed", err) for err in self.ctx.connector_errors]
        for cid, name, status, how in rows:
            row = QHBoxLayout()
            ok = status == STATUS_TESTED
            name_lab = label(name, None)
            name_lab.setToolTip(how)
            row.addWidget(name_lab, 1)
            text = {STATUS_TESTED: "Working", "untested": "Not tested yet", "failed": "Couldn't load"}.get(
                status, status.capitalize())
            pill = label(text, "pillAccent" if ok else "pillWarning")
            pill.setToolTip({"untested": "Built, but not yet checked against the real site. "
                                         "Results may be missing or wrong until it is."}.get(status, how))
            row.addWidget(pill)
            if cid:
                sw = ToggleSwitch(cid not in off, f"Search {name}")
                sw.toggled.connect(lambda on, cid=cid: self._set_source(cid, on))
                row.addWidget(sw)
            self.retailer_rows.addLayout(row)
        if not rows:
            self.retailer_rows.addWidget(label("None yet. eBay and Best Buy come next (each needs a free key).",
                                               "caption"))

        _ = t
        n = self.ctx.products.count_by_source("sample")
        self.sample_status.setText(f"{n} SAMPLE products loaded" if n else "None loaded")
        self.drop_btn.setVisible(bool(n))
        self.load_btn.setVisible(not n)

    # ---------- saving ----------
    def _save_currency(self):
        currency = self.currency.text().strip() or "$"
        if currency == self.ctx.currency:
            return
        self.ctx.settings.set("currency", currency)
        self.ctx.reload_units()
        self.window.changed()
        self.window.notify("Currency saved. Price boxes update after a restart.")

    def _save_units(self):
        self.ctx.settings.set("display_units", {f: c.currentData() for f, c in self.display.items()})
        self.ctx.reload_units()
        self.window.changed()
        self.window.notify("Unit prices updated.")

    def add_unit(self):
        name = self.unit_name.text().strip()
        per_unit = self.unit_base.currentData()
        try:
            self.ctx.catalog.add_custom(name, per_unit=per_unit, factor=self.unit_factor.value())
        except ValueError as exc:
            self.unit_error.setText(str(exc))
            self.unit_error.show()
            return
        custom = self.ctx.settings.get("custom_units") or []
        custom.append({"name": name, "per_unit": per_unit, "factor": self.unit_factor.value()})
        self.ctx.settings.set("custom_units", custom)
        self.ctx.reload_units()
        self.unit_name.clear()
        self.unit_factor.setValue(1)
        self.window.changed()
        self.window.notify(f"Added the unit “{name}”.")

    def remove_unit(self):
        row = self.units_list.currentRow()
        custom = self.ctx.settings.get("custom_units") or []
        if 0 <= row < len(custom):
            removed = custom.pop(row)
            self.ctx.settings.set("custom_units", custom)
            self.ctx.reload_units()
            self.window.changed()

            def undo():
                items = self.ctx.settings.get("custom_units") or []
                items.insert(row, removed)
                self.ctx.settings.set("custom_units", items)
                self.ctx.reload_units()
                self.window.changed()
            self.window.notify(f"Removed “{removed['name']}”.", "Undo", undo)

    def load_samples(self):
        added = starter_data.add_sample_data(self.ctx)
        self.window.changed()
        self.window.notify(f"Added {added} SAMPLE products." if added else "Practice data is already loaded.")

    def remove_samples(self):
        box = QMessageBox(QMessageBox.Icon.Question, "Remove practice data",
                          "Remove all SAMPLE products and their prices?\nYour own products are not affected.",
                          parent=self)
        remove = box.addButton("Remove", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is remove:
            removed = starter_data.remove_sample_data(self.ctx)
            self.window.changed()
            self.window.notify(f"Removed {removed} SAMPLE products.")

    def add_examples(self):
        added = starter_data.add_example_profiles(self.ctx)
        self.window.changed()
        self.window.notify(f"Added {added} example profiles." if added else "The example profiles already exist.")


    def _set_source(self, cid: str, on: bool):
        off = set(self.ctx.settings.get("disabled_sources") or [])
        off.discard(cid) if on else off.add(cid)
        self.ctx.settings.set("disabled_sources", sorted(off))

    def _save_browser_stores(self):
        self.ctx.settings.set("browser_stores", [k for k, cb in self._store_boxes.items() if cb.isChecked()])


_unused = (QSpinBox,)

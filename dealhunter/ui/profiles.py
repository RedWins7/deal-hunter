"""
Search profiles: each profile is a card with an on/off switch, a short summary
of its rules, and how many deals it matches. Clicking "deals" opens them.

The editor keeps the essentials up front and tucks the rest under
"More options" (progressive disclosure). Problems are shown next to the field.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QGridLayout, QHBoxLayout, QLineEdit,
                               QMenu, QMessageBox, QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from ..core.models import CONDITIONS, SearchProfile
from ..core.units import family_label
from . import icons, theme
from .common import fit_to_screen, join_list, money_spin, set_spin_optional, split_list, spin_value_or_none
from .widgets import (replace_scroll_widget, FlowLayout, Card, Collapsible, EmptyState, PageHeader, ToggleSwitch, button, icon_button, label,
                      repolish)

DISCOUNT_CHOICES = [("No minimum", 0), ("10% off or more", 10), ("25% off or more", 25), ("50% off or more", 50),
                    ("70% off or more", 70), ("90% off or more", 90), ("Other amount…", -1)]
INTERVALS = [("Every 30 minutes", 30), ("Every hour", 60), ("Every 3 hours", 180), ("Every 6 hours", 360),
             ("Every 12 hours", 720), ("Once a day", 1440)]


# ------------------------------------------------------------------ editor
class ProfileDialog(QDialog):
    def __init__(self, ctx, profile: SearchProfile | None = None, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.profile = profile or SearchProfile(name="")
        self.setWindowTitle("Edit profile" if profile else "New search profile")
        fit_to_screen(self, 700, 760)
        cur = ctx.currency
        p = self.profile

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        col = QVBoxLayout(body)
        col.setContentsMargins(28, 22, 28, 12)
        col.setSpacing(16)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        self._scroll = scroll

        col.addWidget(label("Edit profile" if profile else "New search profile", "title"))

        # --- What you're looking for ---
        col.addWidget(label("What you're looking for", "section"))
        form = self._form()
        self.name = QLineEdit(p.name)
        self.name.setPlaceholderText("e.g. Cat food")
        self.name_error = label("", "error")
        self.name_error.hide()
        self.keywords = QLineEdit(join_list(p.keywords))
        self.keywords.setPlaceholderText("cat food, Friskies, Fancy Feast")
        self.keywords.setToolTip("Separate with commas. A product matches if its name, brand or category "
                                 "contains ANY of these words.")
        self.categories = QLineEdit(join_list(p.categories))
        self.categories.setPlaceholderText("Pet Supplies")
        self.categories.setToolTip("Products in these categories always match. Separate with commas.")
        form.addRow("Name", self._with_error(self.name, self.name_error))
        form.addRow("Keywords", self.keywords)
        form.addRow("Categories", self.categories)
        col.addLayout(form)

        # --- What counts as a deal ---
        col.addWidget(label("What counts as a deal", "section"))
        form = self._form()
        disc_row = QHBoxLayout()
        disc_row.setSpacing(8)
        self.discount = QComboBox()
        for text, v in DISCOUNT_CHOICES:
            self.discount.addItem(text, v)
        self.custom_discount = QSpinBox()
        self.custom_discount.setRange(1, 100)
        self.custom_discount.setSuffix("% off")
        value = int(p.min_discount_pct)
        idx = self.discount.findData(value)
        if idx >= 0:
            self.discount.setCurrentIndex(idx)
            self.custom_discount.setValue(60)
        else:
            self.discount.setCurrentIndex(self.discount.findData(-1))
            self.custom_discount.setValue(value)
        self.custom_discount.setVisible(self.discount.currentData() == -1)
        self.discount.currentIndexChanged.connect(
            lambda: self.custom_discount.setVisible(self.discount.currentData() == -1))
        disc_row.addWidget(self.discount, 1)
        disc_row.addWidget(self.custom_discount, 1)
        self.max_price = money_spin(currency=cur)
        set_spin_optional(self.max_price, p.max_price)
        self.max_price.setToolTip("Total price including shipping, minus coupons. Leave at “No limit” for any price.")
        unit_row = QHBoxLayout()
        unit_row.setSpacing(8)
        self.max_unit = money_spin(currency=cur)
        self.max_unit.setDecimals(3)
        self.max_unit.setSingleStep(0.05)
        set_spin_optional(self.max_unit, p.max_unit_price)
        self.unit = QComboBox()
        self.unit.addItem("per…", None)
        for family in ctx.catalog.families():
            for u in ctx.catalog.units_in_family(family):
                self.unit.addItem(f"per {u.key}", u.key)
                self.unit.setItemData(self.unit.count() - 1, family_label(family), Qt.ItemDataRole.ToolTipRole)
        idx = self.unit.findData(p.unit_price_unit)
        self.unit.setCurrentIndex(idx if idx >= 0 else 0)
        unit_row.addWidget(self.max_unit, 1)
        unit_row.addWidget(self.unit, 1)
        self.unit_error = label("", "error")
        self.unit_error.hide()
        unit_host = QWidget()
        uh = QVBoxLayout(unit_host)
        uh.setContentsMargins(0, 0, 0, 0)
        uh.setSpacing(4)
        uh.addLayout(unit_row)
        uh.addWidget(self.unit_error)
        self.min_score = QSpinBox()
        self.min_score.setRange(0, 100)
        self.min_score.setSpecialValueText("Any")
        self.min_score.setValue(p.min_deal_score)
        self.min_score.setToolTip("Only deals with at least this Deal Score (0–100)")
        form.addRow("Minimum discount", disc_row)
        self.unknown_discount = QCheckBox("Also show deals whose discount isn't known")
        self.unknown_discount.setToolTip("Deal sites like Slickdeals often list only the sale price. "
                                         "These deals show as “Discount unknown”.")
        self.unknown_discount.setChecked(p.include_unknown_discount)
        self.unknown_discount.setVisible(self.discount.currentData() != 0)
        self.discount.currentIndexChanged.connect(
            lambda: self.unknown_discount.setVisible(self.discount.currentData() != 0))
        form.addRow("", self.unknown_discount)
        form.addRow("Max price", self.max_price)
        form.addRow("Max unit price", unit_host)
        form.addRow("Min deal score", self.min_score)
        col.addLayout(form)

        # --- More options ---
        more = QWidget()
        form = self._form(more)
        self.basis = QComboBox()
        self.basis.addItem("Real discount (checked against history)", "verified")
        self.basis.addItem("Store's advertised discount", "claimed")
        self.basis.setCurrentIndex(max(0, self.basis.findData(p.discount_basis)))
        self.basis.setToolTip("Real discount ignores “was” prices that look inflated. Recommended.")
        self.preferred = QLineEdit(join_list(p.preferred_brands))
        self.preferred.setPlaceholderText("Brands you like")
        self.only_preferred = QCheckBox("Only these brands")
        self.only_preferred.setChecked(p.only_preferred_brands)
        brand_row = QVBoxLayout()
        brand_row.setSpacing(6)
        brand_row.addWidget(self.preferred)
        brand_row.addWidget(self.only_preferred)
        self.excluded = QLineEdit(join_list(p.excluded_brands))
        self.excluded.setPlaceholderText("Brands to never show")
        self.retailers = QLineEdit(join_list(p.retailers))
        self.retailers.setPlaceholderText("All stores")
        cond_host = QWidget()
        cond_row = FlowLayout(cond_host, 14)
        self.conditions = {}
        for c in CONDITIONS:
            cb = QCheckBox(c)
            cb.setChecked(not p.conditions or c in p.conditions)
            self.conditions[c] = cb
            cond_row.addWidget(cb)
        self.include_unknown = QCheckBox("Include items that can't be compared by size")
        self.include_unknown.setChecked(p.include_unknown_unit_price)
        self.max_ship = money_spin(no_limit_text="No limit", currency=cur)
        set_spin_optional(self.max_ship, p.max_shipping)
        self.free_ship = QCheckBox("Free shipping only")
        self.free_ship.setChecked(p.free_shipping_only)
        ship_row = QVBoxLayout()
        ship_row.setSpacing(6)
        ship_row.addWidget(self.max_ship)
        ship_row.addWidget(self.free_ship)
        self.at_low = QCheckBox("Only at the lowest price ever seen")
        self.at_low.setChecked(p.only_at_historical_low)
        form.addRow("Discount type", self.basis)
        form.addRow("Preferred brands", brand_row)
        form.addRow("Excluded brands", self.excluded)
        form.addRow("Stores", self.retailers)
        form.addRow("Condition", cond_host)
        form.addRow("Max shipping", ship_row)
        form.addRow("", self.include_unknown)
        form.addRow("", self.at_low)
        self.notify = QCheckBox("Notify me")
        self.notify.setChecked(p.notify_enabled)
        self.notify_score = QSpinBox()
        self.notify_score.setRange(0, 100)
        self.notify_score.setValue(p.notify_min_score)
        self.notify_score.setPrefix("when score ≥ ")
        notify_row = QHBoxLayout()
        notify_row.addWidget(self.notify)
        notify_row.addWidget(self.notify_score, 1)
        self.interval = QComboBox()
        for text, minutes in INTERVALS:
            self.interval.addItem(text, minutes)
        idx = self.interval.findData(p.check_interval_minutes)
        self.interval.setCurrentIndex(idx if idx >= 0 else 3)
        form.addRow("Alerts", notify_row)
        form.addRow("Check stores", self.interval)
        soon = label("Alerts and automatic checks start in a later update.", "caption")
        form.addRow("", soon)
        col.addWidget(Collapsible("More options", more, expanded=False))
        col.addStretch(1)

        # --- Footer ---
        footer = QWidget()
        footer.setObjectName("DialogFooter")
        t = theme.current()
        footer.setStyleSheet(f"#DialogFooter {{ background: {t.surface}; border-top: 1px solid {t.border}; }}")
        row = QHBoxLayout(footer)
        row.setContentsMargins(28, 12, 28, 12)
        self.active = QCheckBox("Profile is on")
        self.active.setChecked(p.active)
        self.active.setToolTip("Only deals from profiles that are on appear on the Deals page")
        row.addWidget(self.active)
        row.addStretch(1)
        row.addWidget(button("Cancel", slot=self.reject))
        save = button("Save profile", "primary", slot=self._save)
        save.setDefault(True)
        row.addWidget(save)
        outer.addWidget(footer)

        self.name.textChanged.connect(lambda: self._set_error(self.name, self.name_error, ""))
        self.unit.currentIndexChanged.connect(lambda: self._set_error(self.unit, self.unit_error, ""))
        self.name.setFocus()

    def showEvent(self, event):
        from .widgets import align_forms, widen_to_fit
        align_forms(self)
        widen_to_fit(self, self._scroll)
        super().showEvent(event)

    @staticmethod
    def _form(parent=None) -> QFormLayout:
        form = QFormLayout(parent) if parent else QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(10)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        return form

    @staticmethod
    def _with_error(field: QWidget, error: QWidget) -> QWidget:
        host = QWidget()
        v = QVBoxLayout(host)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        v.addWidget(field)
        v.addWidget(error)
        return host

    @staticmethod
    def _set_error(field: QWidget, error_label, text: str):
        field.setProperty("invalid", "true" if text else "false")
        repolish(field)
        error_label.setText(text)
        error_label.setVisible(bool(text))

    def _save(self):
        name = self.name.text().strip()
        ok = True
        if not name:
            self._set_error(self.name, self.name_error, "Give the profile a name.")
            ok = False
        elif any(x.name.lower() == name.lower() and x.id != self.profile.id for x in self.ctx.profiles.list()):
            self._set_error(self.name, self.name_error, f"You already have a profile called “{name}”.")
            ok = False
        max_unit = spin_value_or_none(self.max_unit)
        unit = self.unit.currentData()
        if max_unit is not None and not unit:
            self._set_error(self.unit, self.unit_error, "Choose a unit, e.g. “per lb”.")
            ok = False
        if not ok:
            self.name.setFocus() if self.name_error.isVisible() else self.unit.setFocus()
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
        p.include_unknown_discount = self.unknown_discount.isChecked()
        p.max_shipping, p.free_shipping_only = spin_value_or_none(self.max_ship), self.free_ship.isChecked()
        p.min_deal_score, p.only_at_historical_low = self.min_score.value(), self.at_low.isChecked()
        p.notify_enabled, p.notify_min_score = self.notify.isChecked(), self.notify_score.value()
        p.check_interval_minutes = self.interval.currentData()
        self.ctx.profiles.save(p)
        self.accept()


# ------------------------------------------------------------------ cards
def rule_chips(p: SearchProfile, currency: str) -> list[str]:
    chips = []
    if p.min_discount_pct:
        chips.append(f"{p.min_discount_pct:g}%+ off")
    if p.max_price is not None:
        chips.append(f"Under {currency}{p.max_price:,.2f}")
    if p.max_unit_price is not None and p.unit_price_unit:
        chips.append(f"≤ {currency}{p.max_unit_price:g}/{p.unit_price_unit}")
    if p.min_deal_score:
        chips.append(f"Score {p.min_deal_score}+")
    if p.free_shipping_only:
        chips.append("Free shipping")
    if p.only_at_historical_low:
        chips.append("Lowest price only")
    return chips or ["Any price"]


class ProfileCard(Card):
    def __init__(self, page: "ProfilesPage", p: SearchProfile, report):
        super().__init__(padding=18, spacing=10, clickable=True)
        self.page, self.profile = page, p
        self.setMinimumWidth(290)
        self.setToolTip("Click to edit")
        t = theme.current()
        cur = page.ctx.currency

        top = QHBoxLayout()
        top.setSpacing(8)
        name = label(p.name, "section")
        name.setStyleSheet("font-size: 12.5pt;")
        top.addWidget(name, 1)
        self.switch = ToggleSwitch(p.active, f"Turn {p.name} on or off")
        self.switch.setToolTip("On: its deals show on the Deals page. Off: they're hidden.")
        self.switch.toggled.connect(lambda on: page.set_active(p, on))
        top.addWidget(self.switch)
        self.body.addLayout(top)

        what = join_list(p.keywords[:4]) + ("…" if len(p.keywords) > 4 else "")
        if p.categories:
            what = (what + " · " if what else "") + join_list(p.categories)
        self.body.addWidget(label(what or "Any product", "caption", wrap=True))

        chips_host = QWidget()
        chips = FlowLayout(chips_host, 6)
        for text in rule_chips(p, cur):
            chips.addWidget(label(text, "pill"))
        self.body.addWidget(chips_host)
        self.body.addStretch(1)

        bottom = QHBoxLayout()
        bottom.setSpacing(4)
        matches = report.deals
        if matches:
            deals = button(f"See {matches} deal{'s' if matches != 1 else ''}  →", "link",
                           tooltip="See this profile's deals", slot=lambda: page.show_deals(p))
        elif report.near_misses:
            n = report.near_misses
            deals = label(f"{n} product{'s' if n != 1 else ''}, none {report.main_reason.removeprefix('not ')} yet",
                          "caption")
            deals.setToolTip(f"{n} of your products fit this profile, but {'they' if n != 1 else 'it'} "
                             f"{'are' if n != 1 else 'is'} {report.main_reason}. Lower the rule, or record new "
                             "prices when they drop.")
        else:
            deals = label("No products like this yet", "caption")
            deals.setToolTip("None of your products match this profile's keywords or categories.")
        bottom.addWidget(deals)
        bottom.addStretch(1)
        more = icon_button("more", f"More actions for {p.name}")
        more.setPopupMode(more.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(more)
        menu.addAction(icons.icon("edit", t.text_muted, 16), "Edit…", lambda: page.edit(p))
        menu.addAction(icons.icon("copy", t.text_muted, 16), "Duplicate", lambda: page.duplicate(p))
        menu.addSeparator()
        menu.addAction(icons.icon("trash", t.danger, 16), "Delete", lambda: page.delete(p))
        more.setMenu(menu)
        bottom.addWidget(more)
        self.body.addLayout(bottom)
        self.clicked.connect(lambda: page.edit(p))
        if not p.active:
            name.setStyleSheet(f"font-size: 12.5pt; color: {t.text_subtle};")


class ProfilesPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.ctx = window.ctx
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(16)
        self.header = PageHeader("Search profiles", "Tell Deal Hunter what you want. Only profiles that are on "
                                 "show deals.")
        self.header.add_action(button("New profile", "primary", "plus", slot=self.new))
        col.addWidget(self.header)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        col.addWidget(self.scroll, 1)
        self.cards: list[ProfileCard] = []
        self._columns = 0
        window.bus.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        profiles = self.ctx.profiles.list()
        deals = self.ctx.evaluate_deals()
        on = sum(1 for p in profiles if p.active)
        if profiles:
            self.header.subtitle.setText(f"{on} of {len(profiles)} on. Only profiles that are on show deals.")
        host = QWidget()
        if not profiles:
            v = QVBoxLayout(host)
            empty = EmptyState("profiles", "No search profiles yet",
                               "A profile describes what you want, like “Cat food, 50% off or more”.")
            empty.add_action(button("New profile", "primary", "plus", slot=self.new))
            empty.add_action(button("Add examples", slot=self._examples))
            v.addWidget(empty)
            self.cards = []
            replace_scroll_widget(self.scroll, host)
            return
        from ..services.deal_engine import profile_report
        self.cards = [ProfileCard(self, p, profile_report(p, deals, self.ctx.catalog, self.ctx.currency))
                      for p in profiles]
        self._columns = 0
        self._host = host
        self._grid = QGridLayout(host)
        self._grid.setContentsMargins(0, 0, 6, 0)
        self._grid.setSpacing(14)
        replace_scroll_widget(self.scroll, host)
        self._layout_cards()

    def _layout_cards(self):
        if not self.cards:
            return
        width = max(self.scroll.viewport().width(), 300)
        columns = max(1, min(4, width // 330))
        if columns == self._columns:
            return
        self._columns = columns
        for c in self.cards:
            self._grid.removeWidget(c)
        for i, c in enumerate(self.cards):
            self._grid.addWidget(c, i // columns, i % columns)
        for c in range(4):
            self._grid.setColumnStretch(c, 1 if c < columns else 0)
        self._grid.setRowStretch(len(self.cards) // columns + 1, 1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout_cards()

    def showEvent(self, event):
        super().showEvent(event)
        self._columns = 0
        self._layout_cards()

    # ---------- actions ----------
    def set_active(self, p: SearchProfile, on: bool):
        self.ctx.profiles.set_active(p.id, on)
        self.window.changed()
        msg = f"“{p.name}” is on. Its deals now show." if on else f"“{p.name}” is off. Its deals are hidden."
        self.window.notify(msg, "Undo", lambda: (self.ctx.profiles.set_active(p.id, not on), self.window.changed()))

    def show_deals(self, p: SearchProfile):
        self.window.go_to("deals")
        self.window.dashboard.show_profile(p.id)

    def new(self):
        dialog = ProfileDialog(self.ctx, None, self)
        if dialog.exec():
            self.window.changed()
            self.window.notify(f"Profile “{dialog.profile.name}” created.")

    def edit(self, p: SearchProfile):
        fresh = self.ctx.profiles.get(p.id) or p
        if ProfileDialog(self.ctx, fresh, self).exec():
            self.window.changed()
            self.window.notify("Profile saved.")

    def duplicate(self, p: SearchProfile):
        copy = self.ctx.profiles.duplicate(p.id)
        self.window.changed()
        if copy:
            self.window.notify(f"Created “{copy.name}”.", "Edit", lambda: self.edit(copy))

    def delete(self, p: SearchProfile):
        snapshot = self.ctx.profiles.get(p.id)
        self.ctx.profiles.delete(p.id)
        self.window.changed()

        def undo():
            if snapshot:
                snapshot.id = None
                self.ctx.profiles.save(snapshot)
                self.window.changed()
        self.window.notify(f"Deleted “{p.name}”. Your products are kept.", "Undo", undo)

    def _examples(self):
        from ..services import starter_data
        n = starter_data.add_example_profiles(self.ctx)
        self.window.changed()
        self.window.notify(f"Added {n} example profiles.")


_unused = (QMessageBox,)

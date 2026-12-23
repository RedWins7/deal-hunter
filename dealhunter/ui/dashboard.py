"""
The Deals dashboard: every scored deal in a sortable table, with filters on top
and a plain-language explanation of the selected deal underneath.
"""

from __future__ import annotations

import html
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QPushButton, QSpinBox, QSplitter,
                               QTableView, QTextBrowser, QVBoxLayout, QWidget)

from ..core.models import CONDITIONS, source_label
from ..core.units import format_unit_price
from ..services.app_context import AppContext
from ..services.deal_engine import Deal, QuickFilters, apply_quick_filters
from .common import SAMPLE_BG, SAMPLE_COLOR, DataBus, local_time, money, money_spin, pct, score_colors, spin_value_or_none
from .product_dialogs import HistoryDialog, PriceDialog

COLUMNS = ["", "Product", "Category", "Retailer", "You pay", "'Was' price", "Discount", "Real discount",
           "Unit price", "Deal score", "Lowest seen", "Link", "Last checked", "Discovered", "Source"]
COL_IMG, COL_NAME, COL_CAT, COL_RET, COL_PRICE, COL_REF, COL_DISC, COL_REAL, COL_UNIT, COL_SCORE, \
    COL_LOW, COL_LINK, COL_CHECKED, COL_FOUND, COL_SOURCE = range(len(COLUMNS))
SORT_ROLE = Qt.ItemDataRole.UserRole + 1

DISCOUNT_PRESETS = [("Any discount", 0), ("10% off or more", 10), ("25% off or more", 25),
                    ("50% off or more", 50), ("70% off or more", 70), ("90% off or more", 90),
                    ("Custom…", -1)]


class DealTableModel(QAbstractTableModel):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.deals: list[Deal] = []
        self.unit_key: str | None = None     # show unit prices in this unit (from a profile)
        self._thumbs: dict[str, QPixmap | None] = {}

    def set_deals(self, deals: list[Deal], unit_key: str | None):
        self.beginResetModel()
        self.deals, self.unit_key = deals, unit_key
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.deals)

    def columnCount(self, parent=QModelIndex()):
        return len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return COLUMNS[section]
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.ToolTipRole:
            return {
                COL_PRICE: "Total cost: price + shipping − coupons",
                COL_DISC: "The discount the store advertises, compared with its 'was' price",
                COL_REAL: "The discount compared with the USUAL price Deal Hunter has actually seen",
                COL_UNIT: "Total cost (including shipping and coupons) per unit of size",
                COL_SCORE: "0–100. Higher is better. Select a row to see why.",
                COL_LOW: "The lowest price Deal Hunter has recorded for this product",
            }.get(section)
        return None

    def _unit_price(self, d: Deal):
        if self.unit_key:
            value = d.unit_price_in(self.ctx.catalog, self.unit_key)
            if value is not None:
                return value, self.unit_key
        return d.unit_price, d.unit

    def _thumb(self, path: str) -> QPixmap | None:
        if path not in self._thumbs:
            pix = None
            if path and not path.lower().startswith("http") and Path(path).is_file():
                loaded = QPixmap(path)
                if not loaded.isNull():
                    pix = loaded.scaled(40, 40, Qt.AspectRatioMode.KeepAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation)
            self._thumbs[path] = pix
        return self._thumbs[path]

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        d = self.deals[index.row()]
        col = index.column()
        cur = self.ctx.currency
        p = d.product

        if role == Qt.ItemDataRole.DisplayRole:
            unit_value, unit = self._unit_price(d)
            return {
                COL_NAME: p.name,
                COL_CAT: p.category,
                COL_RET: p.retailer,
                COL_PRICE: money(d.total_price, cur),
                COL_REF: money(d.latest.reference_price, cur) + (" ⚠" if d.reference_check.inflated else ""),
                COL_DISC: pct(d.claimed_discount),
                COL_REAL: pct(d.verified_discount) if d.verified_discount is not None else "no history",
                COL_UNIT: format_unit_price(unit_value, unit, cur),
                COL_SCORE: f"{d.score.score}  {d.score.rating}",
                COL_LOW: money(d.stats.lowest, cur) + ("  ★ now" if d.at_historical_low and d.stats.count > 1 else ""),
                COL_LINK: "Open ↗" if p.url else "",
                COL_CHECKED: local_time(d.stats.last_checked),
                COL_FOUND: local_time(p.created_at),
                COL_SOURCE: source_label(p.source),
            }.get(col)

        if role == SORT_ROLE:
            unit_value, _ = self._unit_price(d)
            big = float("inf")
            return {
                COL_IMG: 0, COL_NAME: p.name.lower(), COL_CAT: p.category.lower(), COL_RET: p.retailer.lower(),
                COL_PRICE: d.total_price, COL_REF: d.latest.reference_price or 0,
                COL_DISC: d.claimed_discount if d.claimed_discount is not None else -1,
                COL_REAL: d.verified_discount if d.verified_discount is not None else -1,
                COL_UNIT: unit_value if unit_value is not None else big,
                COL_SCORE: d.score.score, COL_LOW: d.stats.lowest or 0, COL_LINK: p.url,
                COL_CHECKED: d.stats.last_checked.timestamp() if d.stats.last_checked else 0,
                COL_FOUND: p.created_at.timestamp(), COL_SOURCE: p.source,
            }.get(col)

        if role == Qt.ItemDataRole.DecorationRole and col == COL_IMG:
            return self._thumb(p.image)

        if role == Qt.ItemDataRole.BackgroundRole:
            if col == COL_SCORE:
                return score_colors(d.score.score)[0]
            if d.is_sample:
                return SAMPLE_BG
        if role == Qt.ItemDataRole.ForegroundRole:
            if col == COL_SCORE:
                return score_colors(d.score.score)[1]
            if col == COL_LINK:
                return Qt.GlobalColor.blue
            if d.is_sample and col in (COL_NAME, COL_SOURCE):
                return SAMPLE_COLOR
        if role == Qt.ItemDataRole.FontRole and col in (COL_PRICE, COL_SCORE, COL_DISC, COL_REAL):
            font = QFont()
            font.setBold(True)
            return font
        if role == Qt.ItemDataRole.TextAlignmentRole and col in (COL_PRICE, COL_REF, COL_DISC, COL_REAL,
                                                                 COL_UNIT, COL_LOW):
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.ToolTipRole:
            if col == COL_REF and d.reference_check.inflated:
                return "\n".join(d.reference_check.warnings)
            if col == COL_PRICE:
                parts = [f"Price {money(d.price, cur)}"]
                if d.latest.shipping:
                    parts.append(f"+ shipping {money(d.latest.shipping, cur)}")
                if d.latest.coupon:
                    parts.append(f"− coupon {money(d.latest.coupon, cur)}")
                return " ".join(parts) + f" = {money(d.total_price, cur)}"
            if col == COL_LINK:
                return p.url
            if col == COL_SOURCE and d.is_sample:
                return "Demonstration data. These prices are made up and are NOT real."
        return None


class Dashboard(QWidget):
    def __init__(self, ctx: AppContext, bus: DataBus, parent=None):
        super().__init__(parent)
        self.ctx, self.bus = ctx, bus
        self.all_deals: list[Deal] = []
        layout = QVBoxLayout(self)

        # Headline
        self.headline = QLabel()
        self.headline.setTextFormat(Qt.TextFormat.RichText)
        self.headline.setStyleSheet("font-size: 15px;")
        layout.addWidget(self.headline)

        # Filters, row 1
        row1 = QHBoxLayout()
        self.profile = QComboBox()
        self.profile.setMinimumWidth(190)
        self.discount = QComboBox()
        for label, value in DISCOUNT_PRESETS:
            self.discount.addItem(label, value)
        self.custom_discount = QSpinBox()
        self.custom_discount.setRange(1, 100)
        self.custom_discount.setSuffix("% off or more")
        self.custom_discount.setValue(60)
        self.custom_discount.setVisible(False)
        self.basis = QComboBox()
        self.basis.addItem("checked against history", "verified")
        self.basis.addItem("as the store advertises", "claimed")
        self.basis.setToolTip("'Checked against history' uses the real discount vs. the usual price when "
                              "Deal Hunter has one, and ignores 'was' prices that look inflated.")
        self.max_price = money_spin(currency=ctx.currency)
        self.max_price.setToolTip("Show only deals at or below this total price, whatever the discount")
        self.min_score = QSpinBox()
        self.min_score.setRange(0, 100)
        self.min_score.setPrefix("Score ≥ ")
        for w, label in ((self.profile, "Profile:"), (self.discount, "Discount:")):
            row1.addWidget(QLabel(label))
            row1.addWidget(w)
        row1.addWidget(self.custom_discount)
        row1.addWidget(self.basis)
        row1.addWidget(QLabel("Max price:"))
        row1.addWidget(self.max_price)
        row1.addWidget(self.min_score)
        row1.addStretch()
        layout.addLayout(row1)

        # Filters, row 2
        row2 = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search product, brand, category…")
        self.search.setClearButtonEnabled(True)
        self.retailer = QComboBox()
        self.condition = QComboBox()
        self.condition.addItem("Any condition", "")
        for c in CONDITIONS:
            self.condition.addItem(c, c)
        self.free_ship = QCheckBox("Free shipping only")
        self.at_low = QCheckBox("At lowest price seen")
        self.show_sample = QCheckBox("Show SAMPLE data")
        self.show_sample.setChecked(True)
        reset = QPushButton("Reset filters")
        reset.clicked.connect(self.reset_filters)
        row2.addWidget(self.search, 2)
        row2.addWidget(self.retailer)
        row2.addWidget(self.condition)
        row2.addWidget(self.free_ship)
        row2.addWidget(self.at_low)
        row2.addWidget(self.show_sample)
        row2.addWidget(reset)
        layout.addLayout(row2)

        # Table + details
        self.model = DealTableModel(ctx)
        self.proxy = QSortFilterProxyModel()
        self.proxy.setSourceModel(self.model)
        self.proxy.setSortRole(SORT_ROLE)
        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(COL_SCORE, Qt.SortOrder.DescendingOrder)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(False)
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(COL_NAME, QHeaderView.ResizeMode.Stretch)
        header.resizeSection(COL_IMG, 48)
        self.table.doubleClicked.connect(self._double_clicked)
        self.table.selectionModel().selectionChanged.connect(self._show_details)

        details = QWidget()
        dl = QVBoxLayout(details)
        dl.setContentsMargins(0, 0, 0, 0)
        self.details = QTextBrowser()
        self.details.setOpenExternalLinks(True)
        buttons = QHBoxLayout()
        self.open_btn = QPushButton("Open product page")
        self.price_btn = QPushButton("Record new price")
        self.history_btn = QPushButton("Price history")
        self.open_btn.clicked.connect(self._open_link)
        self.price_btn.clicked.connect(self._record_price)
        self.history_btn.clicked.connect(self._history)
        for b in (self.open_btn, self.price_btn, self.history_btn):
            buttons.addWidget(b)
        buttons.addStretch()
        dl.addLayout(buttons)
        dl.addWidget(self.details)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(self.table)
        splitter.addWidget(details)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter, 1)

        for signal in (self.profile.currentIndexChanged, self.basis.currentIndexChanged,
                       self.max_price.valueChanged, self.min_score.valueChanged, self.search.textChanged,
                       self.retailer.currentIndexChanged, self.condition.currentIndexChanged,
                       self.free_ship.toggled, self.at_low.toggled, self.show_sample.toggled,
                       self.custom_discount.valueChanged):
            signal.connect(self.apply_filters)
        self.discount.currentIndexChanged.connect(self._discount_changed)
        bus.changed.connect(self.refresh)
        self.refresh()

    # ---------- loading & filtering ----------
    def refresh(self):
        self.all_deals = self.ctx.evaluate_deals()
        self._fill_combo(self.profile, [("All products", None), ("Any active profile", "active")] +
                         [(f"{p.name}{'' if p.active else ' (inactive)'}", p.id) for p in self.ctx.profiles.list()])
        retailers = sorted({d.product.retailer for d in self.all_deals if d.product.retailer}, key=str.lower)
        self._fill_combo(self.retailer, [("All retailers", "")] + [(r, r) for r in retailers])
        self.apply_filters()

    @staticmethod
    def _fill_combo(combo: QComboBox, items):
        current = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        for label, data in items:
            combo.addItem(label, data)
        idx = combo.findData(current)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        combo.blockSignals(False)

    def _discount_changed(self):
        self.custom_discount.setVisible(self.discount.currentData() == -1)
        self.apply_filters()

    def reset_filters(self):
        for w in (self.profile, self.discount, self.basis, self.retailer, self.condition):
            w.setCurrentIndex(0)
        self.max_price.setValue(0)
        self.min_score.setValue(0)
        self.search.clear()
        self.free_ship.setChecked(False)
        self.at_low.setChecked(False)
        self.show_sample.setChecked(True)

    def current_filters(self) -> QuickFilters:
        disc = self.discount.currentData()
        return QuickFilters(
            min_discount=self.custom_discount.value() if disc == -1 else float(disc or 0),
            discount_basis=self.basis.currentData(),
            max_price=spin_value_or_none(self.max_price),
            min_score=self.min_score.value(),
            retailer=self.retailer.currentData() or "",
            condition=self.condition.currentData() or "",
            text=self.search.text().strip(),
            free_shipping_only=self.free_ship.isChecked(),
            at_historical_low_only=self.at_low.isChecked(),
            show_sample=self.show_sample.isChecked())

    def apply_filters(self):
        deals = self.all_deals
        choice = self.profile.currentData()
        unit_key = None
        profile_name = None
        if choice == "active":
            active = {p.id for p in self.ctx.profiles.list() if p.active}
            deals = [d for d in deals if active & set(d.matching_profiles)]
        elif choice is not None:
            profile = self.ctx.profiles.get(choice)
            if profile:
                deals = [d for d in deals if profile.id in d.matching_profiles]
                unit_key = profile.unit_price_unit
                profile_name = profile.name
        shown = apply_quick_filters(deals, self.current_filters())
        self.model.set_deals(shown, unit_key)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().resizeSection(COL_IMG, 48)
        self.table.horizontalHeader().setSectionResizeMode(COL_NAME, QHeaderView.ResizeMode.Stretch)
        self._update_headline(shown, profile_name)
        self.details.setHtml(self._empty_details_html())

    def _update_headline(self, shown: list[Deal], profile_name: str | None):
        total = len(self.all_deals)
        if total == 0:
            self.headline.setText("<b>No products yet.</b> Go to <b>My Products</b> and click "
                                  "<b>Add product</b>, or load sample data in <b>Settings</b>.")
            return
        best = max((d.score.score for d in shown), default=None)
        great = sum(1 for d in shown if d.score.score >= 75)
        samples = sum(1 for d in shown if d.is_sample)
        text = f"Showing <b>{len(shown)}</b> of {total} products"
        if profile_name:
            text += f" matching profile <b>{html.escape(profile_name)}</b>"
        if best is not None:
            text += f" · best score <b>{best}</b> · <b>{great}</b> rated Great or better"
        if samples:
            text += (f" · <span style='color:#B45309'><b>{samples} SAMPLE</b> (made-up prices, "
                     f"for practice only)</span>")
        self.headline.setText(text)

    # ---------- details ----------
    def selected_deal(self) -> Deal | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        return self.model.deals[self.proxy.mapToSource(rows[0]).row()]

    @staticmethod
    def _empty_details_html() -> str:
        return "<p style='color:#6B7280'>Click a row to see why it got its score.</p>"

    def _show_details(self):
        d = self.selected_deal()
        for b in (self.open_btn, self.price_btn, self.history_btn):
            b.setEnabled(d is not None)
        if d is None:
            self.details.setHtml(self._empty_details_html())
            return
        self.open_btn.setEnabled(bool(d.product.url))
        cur = self.ctx.currency
        bg, fg = score_colors(d.score.score)
        e = html.escape
        parts = [f"<h3 style='margin:0'>{e(d.product.name)}</h3>"]
        if d.is_sample:
            parts.append("<p style='color:#B45309'><b>SAMPLE DATA:</b> this product and its prices are made up "
                         "for demonstration. They are not real.</p>")
        parts.append(
            f"<p><span style='background:{bg.name()};color:{fg.name()};padding:2px 8px;font-size:16px'>"
            f"<b>Deal Score {d.score.score}/100 · {d.score.rating}</b></span> &nbsp; "
            f"<b>{money(d.total_price, cur)}</b> at {e(d.product.retailer)} · {e(source_label(d.product.source))}</p>")
        if d.score.reasons:
            parts.append("<p><b>Why it's a good deal:</b></p><ul>" +
                         "".join(f"<li>✅ {e(r)}</li>" for r in d.score.reasons) + "</ul>")
        if d.score.warnings:
            parts.append("<p><b>Things to know:</b></p><ul>" +
                         "".join(f"<li>⚠ {e(w)}</li>" for w in d.score.warnings) + "</ul>")
        rows = "".join(
            f"<tr><td>{e(c.label)}</td><td align='right'>{c.weight}</td>"
            f"<td align='right'><b>{'—' if c.value is None else f'{c.value * 100:.0f}%'}</b></td>"
            f"<td>{e(c.note)}</td></tr>" for c in d.score.components)
        parts.append("<p><b>Score breakdown</b> (parts marked — couldn't be calculated yet and don't count):</p>"
                     "<table cellspacing='0' cellpadding='3' border='1' style='border-color:#ddd'>"
                     "<tr><th align='left'>Part</th><th>Weight</th><th>Marks</th><th align='left'>Details</th></tr>"
                     f"{rows}</table>")
        self.details.setHtml("".join(parts))

    # ---------- actions ----------
    def _double_clicked(self, index):
        if self.proxy.mapToSource(index).column() == COL_LINK:
            self._open_link()
        else:
            self._history()

    def _open_link(self):
        d = self.selected_deal()
        if d and d.product.url:
            QDesktopServices.openUrl(QUrl(d.product.url))

    def _record_price(self):
        d = self.selected_deal()
        if d and PriceDialog(self.ctx, d.product, self).exec():
            self.bus.changed.emit()

    def _history(self):
        d = self.selected_deal()
        if d:
            dialog = HistoryDialog(self.ctx, d.product, self)
            dialog.exec()
            if dialog.changed:
                self.bus.changed.emit()

"""
The Deals page.

Layout (top to bottom): title, four summary cards, a search + filter bar,
then the deal list on the left and the selected deal's details on the right.

What it shows follows the search profiles: by default, only deals that match
an ACTIVE profile (turning a profile off hides its deals). A note says how many
products are hidden, with a one-click "Show all".
"""

from __future__ import annotations

import html
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QFont, QFontMetrics, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QMessageBox, QScrollArea,
                               QSizePolicy, QSpinBox, QSplitter, QStackedWidget, QTableView, QVBoxLayout,
                               QWidget)

from ..core.models import CONDITIONS, source_label
from ..core.units import format_unit_price
from ..services.deal_engine import VIEW_ACTIVE, VIEW_ALL, Deal, QuickFilters, apply_quick_filters, deals_for_view
from . import icons, theme
from .common import friendly_time, local_time, money, money_spin, pct, spin_value_or_none
from .product_dialogs import HistoryDialog, PriceDialog, ProductDialog
from .search_ui import SearchProgress, SearchRunner
from .widgets import (replace_scroll_widget, shortcut, FlowLayout, Banner, Card, ChipGroup, EmptyState, PageHeader, ProductCellDelegate, ScorePillDelegate,
                      StatCard, button, divider, icon_button, label, meter, repolish, score_badge)

# ------------------------------------------------------------------ columns
# (key, title, shown by default, tooltip)
COLUMNS_VERSION = 2      # raise when a column becomes visible by default, so saved layouts show it
COLUMNS = [
    ("product", "Product", True, "Product name, brand and category"),
    ("score", "Deal score", True, "0–100, higher is better. Click a deal to see why."),
    ("price", "You pay", True, "Total: price + shipping − coupons"),
    ("was", "Was", True, "The regular or list price, as the store or deal post gives it"),
    ("real", "Discount", True, "Bold: confirmed against the usual price Deal Hunter has seen.\n"
                                "Grey: as listed by the store or deal post, not confirmed yet.\n"
                                "Ignores “was” prices that look inflated."),
    ("unit", "Unit price", True, "Total cost per unit of size, so different sizes compare fairly"),
    ("store", "Store", True, ""),
    ("checked", "Checked", False, "When the price was last recorded"),
    ("claimed", "Store's discount", False, "The discount the store advertises"),
    ("low", "Lowest seen", False, "The lowest price Deal Hunter has recorded"),
    ("category", "Category", False, ""),
    ("source", "Source", False, "Where the price came from"),
    ("found", "Added", False, "When the product was added"),
]
KEYS = [c[0] for c in COLUMNS]
SORT_ROLE = Qt.ItemDataRole.UserRole + 1
DEAL_ROLE = Qt.ItemDataRole.UserRole + 2
NUMERIC = {"price", "real", "unit", "claimed", "was", "low"}

DISCOUNT_CHIPS = [("Any", 0), ("25%+", 25), ("50%+", 50), ("70%+", 70), ("90%+", 90)]
PRODUCT_MIN_WIDTH = 190


class DealTableModel(QAbstractTableModel):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.deals: list[Deal] = []
        self.unit_key: str | None = None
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
        if orientation != Qt.Orientation.Horizontal:
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return COLUMNS[section][1]
        if role == Qt.ItemDataRole.ToolTipRole:
            return COLUMNS[section][3] or None
        if role == Qt.ItemDataRole.TextAlignmentRole and KEYS[section] in NUMERIC:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return None

    def unit_price(self, d: Deal):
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
                    pix = loaded.scaled(72, 72, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                        Qt.TransformationMode.SmoothTransformation)
            self._thumbs[path] = pix
        return self._thumbs[path]

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        d = self.deals[index.row()]
        key = KEYS[index.column()]
        cur = self.ctx.currency
        p = d.product

        if role == DEAL_ROLE:
            return d
        if role == ProductCellDelegate.ROLE and key == "product":
            subtitle = " · ".join(x for x in (p.brand, p.category) if x)
            return {"name": p.name.replace("[SAMPLE] ", ""), "subtitle": subtitle or p.retailer,
                    "tags": ["SAMPLE"] if d.is_sample else [], "pixmap": self._thumb(p.image)}
        if role == ScorePillDelegate.ROLE and key == "score":
            return (d.score.score, d.score.rating)

        if role == Qt.ItemDataRole.DisplayRole:
            unit_value, unit = self.unit_price(d)
            return {
                "price": money(d.total_price, cur),
                "real": (pct(d.verified_discount) if d.verified_discount is not None
                         else "Unknown" if d.claimed_discount is None
                         else "Check ⚠" if d.reference_check.inflated
                         else pct(d.claimed_discount)),
                "unit": format_unit_price(unit_value, unit, cur) if unit_value is not None else "—",
                "store": p.retailer,
                "checked": friendly_time(d.stats.last_checked),
                "claimed": pct(d.claimed_discount),
                "was": (money(d.latest.reference_price, cur) + ("  ⚠" if d.reference_check.inflated else "")
                        if d.latest.reference_price else "—"),
                "low": money(d.stats.lowest, cur) + ("  ★" if d.at_historical_low and d.stats.count > 1 else ""),
                "category": p.category,
                "source": "SAMPLE" if d.is_sample else source_label(p.source),
                "found": friendly_time(p.created_at),
            }.get(key)

        if role == SORT_ROLE:
            unit_value, _ = self.unit_price(d)
            return {
                "product": p.name.lower(), "score": d.score.score, "price": d.total_price,
                "real": d.verified_discount if d.verified_discount is not None else -1,
                "unit": unit_value if unit_value is not None else float("inf"),
                "store": p.retailer.lower(),
                "checked": d.stats.last_checked.timestamp() if d.stats.last_checked else 0,
                "claimed": d.claimed_discount if d.claimed_discount is not None else -1,
                "was": d.latest.reference_price or 0, "low": d.stats.lowest or 0,
                "category": p.category.lower(), "source": p.source, "found": p.created_at.timestamp(),
            }.get(key)

        t = theme.current()
        if role == Qt.ItemDataRole.ForegroundRole:
            if key == "real" and d.verified_discount is None:
                from PySide6.QtGui import QColor
                return QColor(t.text_subtle)
            if key in ("checked", "store", "category", "found", "source"):
                from PySide6.QtGui import QColor
                return QColor(t.text_muted)
        if role == Qt.ItemDataRole.FontRole:
            if key == "price" or (key == "real" and d.verified_discount is not None):
                f = QFont()
                f.setWeight(QFont.Weight.DemiBold)
                if key == "price":
                    f.setPointSizeF(10.5)
                return f
        if role == Qt.ItemDataRole.TextAlignmentRole and key in NUMERIC:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.ToolTipRole:
            if key == "price":
                parts = [f"Price {money(d.price, cur)}"]
                if d.latest.shipping:
                    parts.append(f"+ shipping {money(d.latest.shipping, cur)}")
                if d.latest.coupon:
                    parts.append(f"− coupon {money(d.latest.coupon, cur)}")
                return " ".join(parts) + f" = {money(d.total_price, cur)}"
            if key == "real":
                if d.verified_discount is None:
                    if d.claimed_discount is None:
                        return ("Discount unknown: only the sale price is listed. Each search adds a "
                                "price check, so Deal Hunter learns the usual price over time.")
                    if not d.reference_check.inflated:
                        return (f"{pct(d.claimed_discount)} off the listed price of "
                                f"{money(d.latest.reference_price, cur)}, as the store or deal post gives it.\n"
                                "Not confirmed yet: Deal Hunter learns the usual price as it keeps checking.")
                    claim = f"\nThe store claims {pct(d.claimed_discount)} off."
                    return ("New: not enough price history yet. Each search adds a check, so Deal Hunter "
                            "learns the usual price over time." + claim)
                return f"The store claims {pct(d.claimed_discount)} off."
            if key == "was" and d.reference_check.inflated:
                return "\n".join(d.reference_check.warnings)
            if key == "product" and d.is_sample:
                return "Practice data: this product and its prices are made up."
            if key == "checked":
                return local_time(d.stats.last_checked)
        return None


class DealProxy(QSortFilterProxyModel):
    def lessThan(self, left, right):
        a, b = left.data(SORT_ROLE), right.data(SORT_ROLE)
        try:
            return a < b
        except TypeError:
            return str(a) < str(b)


# ------------------------------------------------------------------ details panel
class DealDetails(QScrollArea):
    """The right-hand panel: everything about one deal, in plain language."""

    def __init__(self, page: "Dashboard"):
        super().__init__()
        self.page = page
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMinimumWidth(352)
        self.show_deal(None)

    def show_deal(self, d: Deal | None):
        card = Card(padding=20, spacing=12)
        card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        body = card.body
        t = theme.current()
        if d is None:
            empty = EmptyState("deals", "Pick a deal", "Click a row to see its details.")
            body.addWidget(empty)
            replace_scroll_widget(self, self._wrap(card))
            return
        cur = self.page.ctx.currency
        p = d.product

        if d.is_sample:
            tag = label("SAMPLE · made-up prices", "pillWarning")
            tag.setToolTip("Practice data. Remove it any time in Settings.")
            body.addWidget(tag, 0, Qt.AlignmentFlag.AlignLeft)
        name = label(p.name.replace("[SAMPLE] ", ""), "section", wrap=True)
        name.setStyleSheet("font-size: 13pt;")
        body.addWidget(name)
        meta = " · ".join(x for x in (p.retailer, p.brand, p.category, p.condition if p.condition != "New" else "")
                          if x)
        body.addWidget(label(meta, "caption", wrap=True))

        # Price block
        price_row = QHBoxLayout()
        price_row.setSpacing(10)
        price = QLabel(money(d.total_price, cur))
        price.setStyleSheet("font-size: 22pt; font-weight: 700;")
        price.setToolTip("Total you pay: price + shipping − coupons")
        price_row.addWidget(price, 0, Qt.AlignmentFlag.AlignBottom)
        if d.latest.reference_price and d.latest.reference_price > d.price:
            was = QLabel(f"<s>{money(d.latest.reference_price, cur)}</s>")
            was.setProperty("role", "muted")
            was.setToolTip("The store's “was” price")
            price_row.addWidget(was, 0, Qt.AlignmentFlag.AlignBottom)
        price_row.addStretch(1)
        body.addLayout(price_row)

        pills_host = QWidget()
        pills = FlowLayout(pills_host, 6)
        pills.addWidget(score_badge(d.score.score, d.score.rating))
        if d.verified_discount is not None and d.verified_discount > 0:
            pills.addWidget(label(f"{d.verified_discount:.0f}% below usual", "pillAccent"))
        if d.at_historical_low and d.stats.count > 1:
            pills.addWidget(label("Lowest price seen", "pillAccent"))
        if d.reference_check.inflated:
            w = label("“Was” price looks inflated", "pillWarning")
            w.setToolTip("\n".join(d.reference_check.warnings))
            pills.addWidget(w)
        body.addWidget(pills_host)

        unit_value, unit = self.page.model.unit_price(d)
        facts = QGridLayout()
        facts.setHorizontalSpacing(16)
        facts.setVerticalSpacing(6)
        rows = [
            ("Unit price", format_unit_price(unit_value, unit, cur) if unit_value is not None else "Can't compare by size"),
            ("Shipping", "Free" if not d.latest.shipping else money(d.latest.shipping, cur)),
            ("Lowest seen", money(d.stats.lowest, cur)),
            ("Price checks", f"{d.stats.count}  ·  {friendly_time(d.stats.last_checked).lower()}"),
        ]
        if d.latest.coupon:
            rows.insert(2, ("Coupon", f"−{money(d.latest.coupon, cur)}"))
        for r, (k, v) in enumerate(rows):
            facts.addWidget(label(k, "caption"), r, 0)
            val = QLabel(v)
            val.setStyleSheet("font-weight: 600;")
            facts.addWidget(val, r, 1)
        facts.setColumnStretch(1, 1)
        body.addLayout(facts)

        # Actions
        actions = QHBoxLayout()
        actions.setSpacing(8)
        open_btn = button("Open in store", "primary", "external", slot=self.page.open_link)
        open_btn.setEnabled(bool(p.url))
        if not p.url:
            open_btn.setToolTip("No link saved for this product")
        actions.addWidget(open_btn)
        actions.addWidget(button("New price", None, "price", "Record a new price check (Ctrl+R)",
                                 self.page.record_price))
        more = icon_button("more", "More actions")
        more.setPopupMode(more.ToolButtonPopupMode.InstantPopup)
        more.setMenu(self.page.row_menu(d))
        actions.addWidget(more)
        actions.addStretch(1)
        body.addLayout(actions)
        body.addWidget(divider())

        # Why
        if d.score.reasons:
            body.addWidget(label("Why it's a good deal", "section"))
            for reason in d.score.reasons:
                body.addLayout(self._bullet("check", t.primary_text, reason))
        if d.score.warnings:
            body.addWidget(label("Good to know", "section"))
            for warning in d.score.warnings:
                body.addLayout(self._bullet("warning", t.warning, warning))

        # Breakdown (secondary, so collapsed)
        from .widgets import Collapsible
        grid_host = QWidget()
        grid = QGridLayout(grid_host)
        grid.setContentsMargins(4, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        for r, c in enumerate(d.score.components):
            name_lab = label(c.label, None)
            name_lab.setToolTip(c.note)
            grid.addWidget(name_lab, r, 0)
            grid.addWidget(meter(c.value), r, 1)
            val = label("—" if c.value is None else f"{c.value * 100:.0f}%", "caption")
            val.setToolTip(c.note if c.value is not None else "Not enough information yet, so it doesn't count")
            grid.addWidget(val, r, 2)
        grid.setColumnStretch(0, 1)
        body.addWidget(Collapsible("How the score adds up", grid_host, expanded=False))
        body.addWidget(label(f"Source: {'SAMPLE (made up)' if d.is_sample else source_label(p.source)}", "caption"))
        replace_scroll_widget(self, self._wrap(card))

    @staticmethod
    def _bullet(icon_name: str, color: str, text: str) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        ic = QLabel()
        ic.setPixmap(icons.pixmap(icon_name, color, 16))
        ic.setAlignment(Qt.AlignmentFlag.AlignTop)
        ic.setContentsMargins(0, 2, 0, 0)
        row.addWidget(ic)
        row.addWidget(label(text, None, wrap=True), 1)
        return row

    @staticmethod
    def _wrap(card: QWidget) -> QWidget:
        host = QWidget()
        v = QVBoxLayout(host)
        v.setContentsMargins(0, 0, 4, 0)
        v.addWidget(card)
        v.addStretch(1)
        return host


# ------------------------------------------------------------------ page
class Dashboard(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.ctx = window.ctx
        self.all_deals: list[Deal] = []
        self._restoring = False
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(14)

        self.header = PageHeader("Deals", "")
        self.browser_btn = self.header.add_action(button(
            "Open in browser", None, "external", "Search stores that the app can't search, in your web browser",
            self.open_browser))
        self.search_btn = self.header.add_action(button(
            "Search for deals", "primary", "search", "Find deals for your active profiles (Ctrl+N)",
            self.start_search))
        col.addWidget(self.header)
        self.runner = SearchRunner(self.ctx, self)
        self.runner.progress.connect(lambda d, t, w: self.search_progress.set_progress(d, t, w))
        self.runner.done.connect(self._search_done)

        # Summary cards
        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.card_total = StatCard("Deals", "matching your profiles")
        self.card_great = StatCard("Great or better", "score 75+")
        self.card_low = StatCard("At lowest price", "cheapest ever seen")
        self.card_best = StatCard("Best score", "")
        self.card_total.clicked.connect(self.reset_filters)
        self.card_great.clicked.connect(lambda: self._toggle_quick("great"))
        self.card_low.clicked.connect(lambda: self._toggle_quick("low"))
        self.card_best.clicked.connect(self._select_best)
        self.card_total.setToolTip("Click to clear all filters")
        self.card_great.setToolTip("Click to show only deals scoring 75 or more")
        self.card_low.setToolTip("Click to show only products at their lowest recorded price")
        self.card_best.setToolTip("Click to select the best deal")
        for c in (self.card_total, self.card_great, self.card_low, self.card_best):
            cards.addWidget(c, 1)
        col.addLayout(cards)

        # Filter bar
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search deals…")
        self.search.setClearButtonEnabled(True)
        self.search.setToolTip("Search by name, brand, category or store (Ctrl+F)")
        self.search.setMinimumWidth(150)
        self.search.setMaximumWidth(340)
        self.view = QComboBox()
        self.view.setToolTip("Which profiles' deals to show")
        self.view.setMinimumWidth(160)
        self.chips = ChipGroup(DISCOUNT_CHIPS)
        self.chips.setToolTip("Minimum real discount (off the usual price)")
        self.chips.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        disc_label = label("Off:", "caption")
        disc_label.setToolTip(self.chips.toolTip())
        self.more_btn = button("Filters", None, "filter", "More filters")
        self.more_btn.setCheckable(True)
        self.clear_btn = button("Clear", "link", slot=self.reset_filters)
        self.clear_btn.setToolTip("Remove every filter")
        bar.addWidget(self.search, 2)
        bar.addWidget(self.view)
        bar.addSpacing(4)
        bar.addWidget(disc_label)
        bar.addWidget(self.chips)
        bar.addStretch(1)
        bar.addWidget(self.clear_btn)
        bar.addWidget(self.more_btn)
        col.addLayout(bar)

        # More filters (hidden until asked for)
        self.more = Card(padding=14, spacing=8)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        self.max_price = money_spin(currency=self.ctx.currency)
        self.max_price.setToolTip("Only deals at or below this total price")
        self.min_score = QSpinBox()
        self.min_score.setRange(0, 100)
        self.min_score.setSpecialValueText("Any")
        self.retailer = QComboBox()
        self.condition = QComboBox()
        self.condition.addItem("Any condition", "")
        for c in CONDITIONS:
            self.condition.addItem(c, c)
        self.basis = QComboBox()
        self.basis.addItem("Real discount (checked)", "verified")
        self.basis.addItem("Store's claim", "claimed")
        self.basis.setToolTip("Real discount compares with prices Deal Hunter has seen and ignores inflated "
                              "“was” prices. Store's claim uses the advertised discount as-is.")
        self.custom_discount = QSpinBox()
        self.custom_discount.setRange(0, 100)
        self.custom_discount.setSuffix("% off")
        self.custom_discount.setSpecialValueText("Use chips above")
        self.custom_discount.setToolTip("Any exact minimum discount, e.g. 60%")
        self.free_ship = QCheckBox("Free shipping")
        self.at_low = QCheckBox("At lowest price seen")
        self.show_sample = QCheckBox("Show SAMPLE data")
        self.show_sample.setChecked(True)
        fields = [("Max price", self.max_price), ("Min score", self.min_score), ("Store", self.retailer),
                  ("Condition", self.condition), ("Discount type", self.basis), ("Exact discount", self.custom_discount)]
        for i, (text, w) in enumerate(fields):
            r, c = divmod(i, 3)
            grid.addWidget(label(text, "caption"), r * 2, c)
            grid.addWidget(w, r * 2 + 1, c)
        checks = QHBoxLayout()
        checks.setSpacing(20)
        for w in (self.free_ship, self.at_low, self.show_sample):
            checks.addWidget(w)
        checks.addStretch(1)
        self.more.body.addLayout(grid)
        self.more.body.addLayout(checks)
        self.more.hide()
        self.more_btn.toggled.connect(self.more.setVisible)
        col.addWidget(self.more)

        self.search_progress = SearchProgress(self.runner.cancel)
        self.search_progress.hide()
        col.addWidget(self.search_progress)
        self.search_error = Banner("warning")
        self.search_error.action_clicked.connect(self.open_browser)
        self.search_error.hide()
        col.addWidget(self.search_error)
        self.banner = Banner("info")
        self.banner.action_clicked.connect(self._banner_action)
        col.addWidget(self.banner)

        # Table + details
        self.model = DealTableModel(self.ctx)
        self.proxy = DealProxy()
        self.proxy.setSourceModel(self.model)
        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setMouseTracking(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(56)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setItemDelegateForColumn(KEYS.index("product"), ProductCellDelegate(self.table))
        self.table.setItemDelegateForColumn(KEYS.index("score"), ScorePillDelegate(self.table))
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)
        self.table.doubleClicked.connect(lambda _: self.history())
        self.table.setAccessibleName("Deals list")
        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setSectionsMovable(True)
        header.setStretchLastSection(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        header.customContextMenuRequested.connect(self._column_menu)
        header.setToolTip("Right-click to choose columns")
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        widths = {"score": 112, "price": 96, "real": 84, "unit": 96, "store": 100, "checked": 104,
                  "claimed": 120, "was": 90, "low": 110, "category": 130, "source": 110, "found": 110}
        bold = QFont(self.table.font())
        bold.setWeight(QFont.Weight.DemiBold)
        fm = QFontMetrics(bold)
        for k, w in widths.items():
            title = COLUMNS[KEYS.index(k)][1]
            header.resizeSection(KEYS.index(k), max(w, fm.horizontalAdvance(title) + 24))
        for i, c in enumerate(COLUMNS):
            self.table.setColumnHidden(i, not c[2])
        self.table.sortByColumn(KEYS.index("score"), Qt.SortOrder.DescendingOrder)
        self.table.selectionModel().selectionChanged.connect(self._selection_changed)
        self.table.viewport().installEventFilter(self)
        header.sectionResized.connect(self._fit_product_column)

        self.empty = EmptyState("deals", "", "")
        self.list_stack = QStackedWidget()
        self.list_stack.addWidget(self.table)
        self.list_stack.addWidget(self.empty)

        self.details = DealDetails(self)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.addWidget(self.list_stack)
        self.splitter.addWidget(self.details)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setSizes([1000, 352])
        col.addWidget(self.splitter, 1)

        # Live filtering (search waits until typing pauses)
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(180)
        self._search_timer.timeout.connect(self.apply_filters)
        self.search.textChanged.connect(self._search_timer.start)
        for signal in (self.view.currentIndexChanged, self.basis.currentIndexChanged, self.max_price.valueChanged,
                       self.min_score.valueChanged, self.retailer.currentIndexChanged,
                       self.condition.currentIndexChanged, self.free_ship.toggled, self.at_low.toggled,
                       self.show_sample.toggled, self.custom_discount.valueChanged, self.chips.changed):
            signal.connect(self.apply_filters)
        window.bus.changed.connect(self.refresh)
        shortcut("Ctrl+R", self, self.record_price)
        shortcut(Qt.Key.Key_Return, self.table, self.history)
        shortcut(Qt.Key.Key_Delete, self.table, self.delete)
        self.refresh()

    # ---------- data ----------
    def refresh(self):
        selected = self.selected_deal()
        self.all_deals = self.ctx.evaluate_deals()
        profiles = self.ctx.profiles.list()
        active = sum(1 for p in profiles if p.active)
        items = [(f"Active profiles ({active})" if profiles else "All products", VIEW_ACTIVE),
                 ("All products", VIEW_ALL)] if profiles else [("All products", VIEW_ACTIVE)]
        items += [(p.name + ("" if p.active else "  (off)"), p.id) for p in profiles]
        self._fill_combo(self.view, items)
        retailers = sorted({d.product.retailer for d in self.all_deals if d.product.retailer}, key=str.lower)
        self._fill_combo(self.retailer, [("Any store", "")] + [(r, r) for r in retailers])
        self.apply_filters(keep=selected.product.id if selected else None)

    @staticmethod
    def _fill_combo(combo: QComboBox, items):
        current = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        for text, data in items:
            combo.addItem(text, data)
        idx = combo.findData(current)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        combo.blockSignals(False)

    def current_filters(self) -> QuickFilters:
        minimum = self.custom_discount.value() or self.chips.value()
        return QuickFilters(
            min_discount=float(minimum or 0),
            discount_basis=self.basis.currentData(),
            max_price=spin_value_or_none(self.max_price),
            min_score=self.min_score.value(),
            retailer=self.retailer.currentData() or "",
            condition=self.condition.currentData() or "",
            text=self.search.text().strip(),
            free_shipping_only=self.free_ship.isChecked(),
            at_historical_low_only=self.at_low.isChecked(),
            show_sample=self.show_sample.isChecked())

    def _active_filter_count(self) -> int:
        f = self.current_filters()
        return sum([bool(f.min_discount), f.max_price is not None, bool(f.min_score), bool(f.retailer),
                    bool(f.condition), bool(f.text), f.free_shipping_only, f.at_historical_low_only,
                    not f.show_sample, f.discount_basis != "verified"])

    def apply_filters(self, *_, keep: int | None = None):
        if self._restoring:
            return
        if keep is None and (d := self.selected_deal()):
            keep = d.product.id
        profiles = self.ctx.profiles.list()
        view_value = self.view.currentData()
        view = deals_for_view(self.all_deals, profiles, view_value if view_value is not None else VIEW_ACTIVE)
        unit_key, profile = None, None
        if view_value not in (VIEW_ACTIVE, VIEW_ALL, None):
            profile = self.ctx.profiles.get(view_value)
            unit_key = profile.unit_price_unit if profile else None
        shown = apply_quick_filters(view.deals, self.current_filters())
        self.model.set_deals(shown, unit_key)

        # header subtitle
        active = [p for p in profiles if p.active]
        if view_value == VIEW_ALL or not profiles:
            sub = "Everything Deal Hunter has found"
        elif profile is not None:
            sub = f"Deals matching “{profile.name}”" + ("" if profile.active else " (this profile is off)")
        elif not active:
            sub = "All search profiles are off"
        else:
            names = ", ".join(p.name for p in active[:3]) + ("…" if len(active) > 3 else "")
            sub = f"From your active profiles: {names}"
        self.header.subtitle.setText(sub)

        # filter-state controls
        n = self._active_filter_count()
        self.clear_btn.setVisible(n > 0 or view_value not in (VIEW_ACTIVE, None))
        self.more_btn.setText(f"Filters ({n})" if n else "Filters")

        self._update_cards(shown)
        self._update_banner(view, view_value, profile)
        self._update_empty(shown, view)
        self._restore_selection(keep)
        self.window.save_state_soon()

    def _update_cards(self, shown: list[Deal]):
        great = sum(1 for d in shown if d.score.score >= 75)
        low = sum(1 for d in shown if d.at_historical_low and d.stats.count > 1)
        best = max(shown, key=lambda d: d.score.score, default=None)
        self.card_total.set(str(len(shown)), "shown now")
        self.card_great.set(str(great))
        self.card_low.set(str(low))
        if best:
            self.card_best.set(str(best.score.score), best.product.name.replace("[SAMPLE] ", ""))
        else:
            self.card_best.set("—", "")
        f = self.current_filters()
        self.card_great.set_active(f.min_score >= 75)
        self.card_low.set_active(f.at_historical_low_only)

    def _update_banner(self, view, view_value, profile):
        self._banner_kind = None
        if view.reason == "all_off" and self.all_deals:
            self._banner_kind = "profiles"
            self.banner.show_message("All your search profiles are turned off, so no deals are shown.",
                                     "Manage profiles")
        elif view_value == VIEW_ACTIVE and view.hidden:
            self._banner_kind = "all"
            n, near = view.hidden, view.near_misses
            parts = []
            if near:
                parts.append(f"{near} {'don’t' if near != 1 else 'doesn’t'} meet your profiles' deal rules yet")
            if n - near:
                parts.append(f"{n - near} {'aren’t' if n - near != 1 else 'isn’t'} in any profile")
            self.banner.show_message(f"{n} product{'s' if n != 1 else ''} hidden: " + ", ".join(parts) + ".",
                                     "Show all")
        elif profile is not None and not profile.active:
            self._banner_kind = "turn_on"
            self.banner.show_message(f"“{profile.name}” is turned off.", "Turn it on")
        else:
            self.banner.hide()

    def _banner_action(self):
        kind = getattr(self, "_banner_kind", None)
        if kind == "profiles":
            self.window.go_to("profiles")
        elif kind == "all":
            self.view.setCurrentIndex(max(0, self.view.findData(VIEW_ALL)))
        elif kind == "turn_on":
            pid = self.view.currentData()
            self.ctx.profiles.set_active(pid, True)
            self.window.changed()
            self.window.notify("Profile turned on.")

    def _update_empty(self, shown, view):
        self.empty.clear_actions()
        if shown:
            self.list_stack.setCurrentIndex(0)
            self.details.show()
            return
        self.list_stack.setCurrentIndex(1)
        self.details.hide()               # nothing to pick: let the message use the full width
        if not self.all_deals:
            if not self.ctx.profiles.list():
                self.empty.set_text("Tell Deal Hunter what to look for",
                                    "Make a search profile, then search for deals.")
                self.empty.add_action(button("New profile", "primary", "plus",
                                             slot=lambda: self.window.profiles_page.new()))
            else:
                self.empty.set_text("No deals yet", "Search to find deals for your profiles.")
                self.empty.add_action(button("Search for deals", "primary", "search", slot=self.start_search))
            self.empty.add_action(button("Try practice data", slot=self._add_samples))
        elif view.reason == "all_off":
            self.empty.set_text("All profiles are off", "Turn on a search profile to see its deals.")
            self.empty.add_action(button("Manage profiles", "primary", slot=lambda: self.window.go_to("profiles")))
            self.empty.add_action(button("Show all products", slot=self._show_all))
        elif self._active_filter_count():
            self.empty.set_text("No deals match these filters", "Try a smaller discount or fewer filters.")
            self.empty.add_action(button("Clear filters", "primary", slot=self.reset_filters))
        else:
            self.empty.set_text("No deals here yet", "Nothing found matches these rules right now.")
            self.empty.add_action(button("Search again", "primary", "search", slot=self.start_search))
            self.empty.add_action(button("Show everything found", slot=self._show_all))

    # ---------- searching ----------
    def start_search(self):
        reason = self.runner.start()
        if reason == "no_profiles":
            self.window.notify("Turn on a search profile first.", "Profiles", lambda: self.window.go_to("profiles"))
            return
        if reason == "no_sources":
            if any(c.searches for c in self.ctx.connectors):
                self.window.notify("Every store is turned off in Settings.", "Settings",
                                   lambda: self.window.go_to("settings"))
            else:
                self.window.notify("No stores can be searched by the app yet. Open them in your browser.",
                                   "Open in browser", self.open_browser)
            return
        if self.runner.running:
            self.search_error.hide()
            self.search_progress.set_progress(0, 1, "")
            self.search_progress.detail.setText("Starting…")
            self.search_progress.show()
            self.search_btn.setEnabled(False)
            self.search_btn.setText("Searching…")

    def _search_done(self, report):
        self.search_progress.hide()
        self.search_btn.setEnabled(True)
        self.search_btn.setText("Search for deals")
        self.window.changed()
        failed = report.failed_sources
        if failed and not report.offers:
            names = ", ".join(r.name for r in failed)
            why = failed[0].errors[0] if failed[0].errors else "no answer"
            self.search_error.show_message(f"Couldn't search {names}: {why}.", "Open in browser")
            return
        if report.cancelled:
            self.window.notify("Search stopped.")
            return
        deals = len(deals_for_view(self.ctx.evaluate_deals(), self.ctx.profiles.list(), VIEW_ACTIVE).deals)
        if report.offers == 0:
            self.window.notify("Nothing new found. Try other keywords, or open stores in your browser.",
                               "Open in browser", self.open_browser)
        else:
            ended = f" Removed {report.removed_ended} that ended." if report.removed_ended else ""
            self.window.notify(f"Found {report.offers} offers ({report.new_products} new). "
                               f"{deals} deal{'s' if deals != 1 else ''} match your profiles.{ended}")

    def open_browser(self):
        from .search_ui import BrowserDialog
        pid = self.view.currentData()
        BrowserDialog(self.ctx, self, pid if isinstance(pid, int) else None).exec()

    def _show_all(self):
        self.view.setCurrentIndex(max(0, self.view.findData(VIEW_ALL)))

    def _add_samples(self):
        from ..services import starter_data
        starter_data.add_example_profiles(self.ctx)
        n = starter_data.add_sample_data(self.ctx)
        self.window.changed()
        self.window.notify(f"Added {n} SAMPLE products with made-up prices for practice.")

    def reset_filters(self):
        self._restoring = True
        self.view.setCurrentIndex(0)
        self.chips.set_value(0)
        for w in (self.basis, self.retailer, self.condition):
            w.setCurrentIndex(0)
        self.max_price.setValue(0)
        self.min_score.setValue(0)
        self.custom_discount.setValue(0)
        self.search.clear()
        self.free_ship.setChecked(False)
        self.at_low.setChecked(False)
        self.show_sample.setChecked(True)
        self._restoring = False
        self.apply_filters()

    def _toggle_quick(self, which: str):
        if which == "great":
            self.min_score.setValue(0 if self.min_score.value() >= 75 else 75)
        else:
            self.at_low.setChecked(not self.at_low.isChecked())

    def _select_best(self):
        if self.proxy.rowCount():
            self.table.sortByColumn(KEYS.index("score"), Qt.SortOrder.DescendingOrder)
            self.table.selectRow(0)
            self.table.setFocus()

    def show_profile(self, profile_id: int):
        """Called from the Profiles page: show one profile's deals."""
        self.reset_filters()
        idx = self.view.findData(profile_id)
        if idx >= 0:
            self.view.setCurrentIndex(idx)

    # ---------- product column: fill spare room, but never narrower than PRODUCT_MIN_WIDTH ----------
    def eventFilter(self, obj, event):
        from PySide6.QtCore import QEvent
        if obj is self.table.viewport() and event.type() == QEvent.Type.Resize:
            self._fit_product_column()
        return super().eventFilter(obj, event)

    def _fit_product_column(self, *args):
        if getattr(self, "_fitting", False) or (args and args[0] == KEYS.index("product")):
            return
        self._fitting = True
        try:
            header = self.table.horizontalHeader()
            pi = KEYS.index("product")
            others = sum(header.sectionSize(i) for i in range(len(KEYS)) if i != pi and not header.isSectionHidden(i))
            header.resizeSection(pi, max(PRODUCT_MIN_WIDTH, self.table.viewport().width() - others))
        finally:
            self._fitting = False

    # ---------- selection ----------
    def selected_deal(self) -> Deal | None:
        if not hasattr(self, "table"):
            return None
        rows = self.table.selectionModel().selectedRows()
        return rows[0].data(DEAL_ROLE) if rows else None

    def _restore_selection(self, product_id: int | None):
        if product_id is not None:
            for r in range(self.proxy.rowCount()):
                d = self.proxy.index(r, 0).data(DEAL_ROLE)
                if d.product.id == product_id:
                    self.table.selectRow(r)
                    return
        self.table.clearSelection()
        self.details.show_deal(None)

    def _selection_changed(self):
        self.details.show_deal(self.selected_deal())

    # ---------- menus ----------
    def row_menu(self, d: Deal) -> QMenu:
        t = theme.current()
        menu = QMenu(self)
        items = [("external", "Open in store", self.open_link, bool(d.product.url)),
                 ("price", "Record new price…", self.record_price, True),
                 ("history", "Price history", self.history, True),
                 ("edit", "Edit product…", self.edit, True)]
        for icon_name, text, slot, enabled in items:
            act = menu.addAction(icons.icon(icon_name, t.text_muted, 16), text, slot)
            act.setEnabled(enabled)
        menu.addSeparator()
        menu.addAction(icons.icon("trash", t.danger, 16), "Delete product", self.delete)
        return menu

    def _context_menu(self, pos):
        index = self.table.indexAt(pos)
        if not index.isValid():
            return
        self.table.selectRow(index.row())
        d = self.selected_deal()
        if d:
            self.row_menu(d).exec(self.table.viewport().mapToGlobal(pos))

    def _column_menu(self, pos):
        menu = QMenu(self)
        menu.addSection("Show columns")
        for i, (key, title, _, _) in enumerate(COLUMNS):
            if key == "product":
                continue
            act = QAction(title, menu)
            act.setCheckable(True)
            act.setChecked(not self.table.isColumnHidden(i))
            act.toggled.connect(lambda on, i=i: (self.table.setColumnHidden(i, not on), self._fit_product_column(),
                                                 self.window.save_state_soon()))
            menu.addAction(act)
        menu.addSeparator()
        menu.addAction("Reset columns", self._reset_columns)
        menu.exec(self.table.horizontalHeader().mapToGlobal(pos))

    def _reset_columns(self):
        for i, c in enumerate(COLUMNS):
            self.table.setColumnHidden(i, not c[2])
            self.table.horizontalHeader().moveSection(self.table.horizontalHeader().visualIndex(i), i)
        self.window.save_state_soon()

    # ---------- actions ----------
    def open_link(self):
        d = self.selected_deal()
        if d and d.product.url:
            QDesktopServices.openUrl(QUrl(d.product.url))

    def record_price(self):
        d = self.selected_deal()
        if d is None:
            self.window.notify("Select a deal first.")
            return
        if PriceDialog(self.ctx, d.product, self).exec():
            self.window.changed()
            self.window.notify("Price saved. The score has been updated.")

    def history(self):
        d = self.selected_deal()
        if d:
            dialog = HistoryDialog(self.ctx, d.product, self)
            dialog.exec()
            if dialog.changed:
                self.window.changed()

    def edit(self):
        d = self.selected_deal()
        if d and ProductDialog(self.ctx, d.product, self).exec():
            self.window.changed()
            self.window.notify("Product saved.")

    def delete(self):
        d = self.selected_deal()
        if d:
            self.window.products_page.delete_product(d.product)

    # ---------- remembering choices ----------
    def save_state(self) -> dict:
        header = self.table.horizontalHeader()
        return {
            "deals_header": bytes(header.saveState().toHex()).decode(),
            "deals_splitter": bytes(self.splitter.saveState().toHex()).decode(),
            "deals_hidden_cols": [KEYS[i] for i in range(len(KEYS)) if self.table.isColumnHidden(i)],
            "deals_cols_version": COLUMNS_VERSION,
            "deals_filters": {
                "view": self.view.currentData() if self.view.currentData() in (VIEW_ACTIVE, VIEW_ALL) else VIEW_ACTIVE,
                "chip": self.chips.value(), "more_open": self.more_btn.isChecked(),
                "show_sample": self.show_sample.isChecked(), "basis": self.basis.currentData(),
            },
        }

    def restore_state(self, state: dict):
        from PySide6.QtCore import QByteArray
        self._restoring = True
        try:
            if state.get("deals_header") and state.get("deals_cols_version", 1) == COLUMNS_VERSION:
                self.table.horizontalHeader().restoreState(QByteArray.fromHex(state["deals_header"].encode()))
                self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
            if state.get("deals_splitter"):
                self.splitter.restoreState(QByteArray.fromHex(state["deals_splitter"].encode()))
            if "deals_hidden_cols" in state:
                hidden = set(state["deals_hidden_cols"])
                if state.get("deals_cols_version", 1) < COLUMNS_VERSION:
                    hidden -= {c[0] for c in COLUMNS if c[2]}      # newly default columns: show them
                for i, k in enumerate(KEYS):
                    self.table.setColumnHidden(i, k in hidden and k != "product")
            f = state.get("deals_filters") or {}
            if f:
                idx = self.view.findData(f.get("view", VIEW_ACTIVE))
                self.view.setCurrentIndex(max(0, idx))
                self.chips.set_value(f.get("chip", 0))
                self.more_btn.setChecked(bool(f.get("more_open")))
                self.show_sample.setChecked(f.get("show_sample", True))
                self.basis.setCurrentIndex(max(0, self.basis.findData(f.get("basis", "verified"))))
        finally:
            self._restoring = False
        self.apply_filters()


_unused = (html, QFormLayout, QFrame, QMessageBox, repolish)

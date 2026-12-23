"""My products: everything you've added, with search and the actions for one product."""

from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLineEdit, QMenu, QStackedWidget,
                               QTableView, QVBoxLayout, QWidget)

from ..core.models import Product, source_label
from . import icons, theme
from .common import friendly_time, local_time, money
from .product_dialogs import HistoryDialog, PriceDialog, ProductDialog
from .widgets import EmptyState, PageHeader, ProductCellDelegate, button, label, shortcut

COLS = ["Product", "Store", "Size", "Latest price", "Checks", "Last checked"]
ROW_ROLE = Qt.ItemDataRole.UserRole + 3
SORT_ROLE = Qt.ItemDataRole.UserRole + 1


class ProductsModel(QAbstractTableModel):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.rows: list[tuple[Product, list]] = []

    def load(self):
        self.beginResetModel()
        history = self.ctx.products.all_observations()
        self.rows = [(p, history.get(p.id, [])) for p in self.ctx.products.list()]
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(COLS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return COLS[section]
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.TextAlignmentRole and section in (3, 4):
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        p, obs = self.rows[index.row()]
        latest = obs[-1] if obs else None
        c = index.column()
        if role == ROW_ROLE:
            return p
        if role == ProductCellDelegate.ROLE and c == 0:
            return {"name": p.name.replace("[SAMPLE] ", ""),
                    "subtitle": " · ".join(x for x in (p.brand, p.category) if x) or "—",
                    "tags": ["SAMPLE"] if p.is_sample else [], "pixmap": None}
        size = f"{p.quantity_amount:g} {p.quantity_unit}" if p.quantity_unit and p.quantity_amount else "—"
        if role == Qt.ItemDataRole.DisplayRole:
            return [None, p.retailer, size, money(latest.price, self.ctx.currency) if latest else "—",
                    str(len(obs)), friendly_time(latest.observed_at) if latest else "—"][c]
        if role == SORT_ROLE:
            return [p.name.lower(), p.retailer.lower(), (p.quantity_unit or "", p.quantity_amount or 0),
                    latest.price if latest else 0, len(obs),
                    latest.observed_at.timestamp() if latest else 0][c]
        if role == Qt.ItemDataRole.TextAlignmentRole and c in (3, 4):
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.FontRole and c == 3:
            f = QFont()
            f.setWeight(QFont.Weight.DemiBold)
            return f
        if role == Qt.ItemDataRole.ForegroundRole and c in (1, 2, 5):
            return QColor(theme.current().text_muted)
        if role == Qt.ItemDataRole.ToolTipRole:
            if c == 5 and latest:
                return local_time(latest.observed_at)
            if c == 0:
                return "Practice data with made-up prices" if p.is_sample else source_label(p.source)
        return None


class ProductsProxy(QSortFilterProxyModel):
    def __init__(self):
        super().__init__()
        self.text = ""

    def set_text(self, text: str):
        self.text = text.lower().strip()
        self.invalidateFilter()

    def filterAcceptsRow(self, row, parent):
        if not self.text:
            return True
        p = self.sourceModel().rows[row][0]
        hay = f"{p.name} {p.brand} {p.category} {p.retailer}".lower()
        return all(w in hay for w in self.text.split())

    def lessThan(self, left, right):
        a, b = left.data(SORT_ROLE), right.data(SORT_ROLE)
        try:
            return a < b
        except TypeError:
            return str(a) < str(b)


class ProductsPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.ctx = window.ctx
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(14)
        self.header = PageHeader("My products", "Each new price you record builds the history that exposes fake "
                                 "discounts.")
        self.header.add_action(button("Add product", "primary", "plus", "Add a product (Ctrl+N)", self.add))
        col.addWidget(self.header)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search products…")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(340)
        bar.addWidget(self.search, 1)
        bar.addStretch(1)
        self.count = label("", "caption")
        bar.addWidget(self.count)
        self.record_btn = button("New price", None, "price", "Record a new price check (Ctrl+R)", self.record)
        self.history_btn = button("History", None, "history", "See every price recorded", self.history)
        self.edit_btn = button("Edit", None, "edit", "Edit product details", self.edit)
        self.delete_btn = button("", "ghost", "trash", "Delete product (Del)", self.delete)
        for b in (self.record_btn, self.history_btn, self.edit_btn, self.delete_btn):
            bar.addWidget(b)
        col.addLayout(bar)

        self.model = ProductsModel(self.ctx)
        self.proxy = ProductsProxy()
        self.proxy.setSourceModel(self.model)
        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(56)
        self.table.setItemDelegateForColumn(0, ProductCellDelegate(self.table))
        self.table.setAccessibleName("Products list")
        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c, w in enumerate([0, 160, 110, 120, 90, 130]):
            if w:
                header.resizeSection(c, w)
        self.table.doubleClicked.connect(lambda _: self.edit())
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._menu)
        self.table.selectionModel().selectionChanged.connect(self._update_buttons)

        self.empty = EmptyState("products", "No products yet",
                                "Add something you found at any store: its price, size and the store's “was” price.")
        self.empty.add_action(button("Add product", "primary", "plus", slot=self.add))
        self.no_match = EmptyState("search", "No products match your search", "")
        self.no_match.add_action(button("Clear search", slot=self.search.clear))
        self.stack = QStackedWidget()
        for w in (self.table, self.empty, self.no_match):
            self.stack.addWidget(w)
        col.addWidget(self.stack, 1)

        self.search.textChanged.connect(self._filter)
        shortcut(Qt.Key.Key_Delete, self.table, self.delete)
        shortcut(Qt.Key.Key_Return, self.table, self.edit)
        shortcut("Ctrl+R", self, self.record)
        window.bus.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        keep = self.selected()
        self.model.load()
        self._filter()
        if keep:
            for r in range(self.proxy.rowCount()):
                if self.proxy.index(r, 0).data(ROW_ROLE).id == keep.id:
                    self.table.selectRow(r)
                    break

    def _filter(self):
        self.proxy.set_text(self.search.text())
        total, shown = self.model.rowCount(), self.proxy.rowCount()
        self.stack.setCurrentIndex(1 if total == 0 else (2 if shown == 0 else 0))
        self.count.setText(f"{shown} of {total}" if shown != total else (f"{total} product{'s' if total != 1 else ''}"
                                                                         if total else ""))
        self._update_buttons()

    def _update_buttons(self):
        on = self.selected() is not None
        for b in (self.record_btn, self.history_btn, self.edit_btn, self.delete_btn):
            b.setEnabled(on)
            b.setVisible(self.model.rowCount() > 0)

    def selected(self) -> Product | None:
        rows = self.table.selectionModel().selectedRows()
        return rows[0].data(ROW_ROLE) if rows else None

    def _menu(self, pos):
        index = self.table.indexAt(pos)
        if not index.isValid():
            return
        self.table.selectRow(index.row())
        t = theme.current()
        menu = QMenu(self)
        menu.addAction(icons.icon("price", t.text_muted, 16), "Record new price…", self.record)
        menu.addAction(icons.icon("history", t.text_muted, 16), "Price history", self.history)
        menu.addAction(icons.icon("edit", t.text_muted, 16), "Edit…", self.edit)
        menu.addSeparator()
        menu.addAction(icons.icon("trash", t.danger, 16), "Delete", self.delete)
        menu.exec(self.table.viewport().mapToGlobal(pos))

    # ---------- actions ----------
    def add(self):
        dialog = ProductDialog(self.ctx, None, self)
        if dialog.exec():
            self.window.changed()
            self.window.notify(f"Added “{dialog.product.name}”.")

    def edit(self):
        p = self.selected()
        if p and ProductDialog(self.ctx, p, self).exec():
            self.window.changed()
            self.window.notify("Product saved.")

    def record(self):
        p = self.selected()
        if p is None:
            return
        if PriceDialog(self.ctx, p, self).exec():
            self.window.changed()
            self.window.notify("Price saved.")

    def history(self):
        p = self.selected()
        if p:
            dialog = HistoryDialog(self.ctx, p, self)
            dialog.exec()
            if dialog.changed:
                self.window.changed()

    def delete(self):
        p = self.selected()
        if p:
            self.delete_product(p)

    def delete_product(self, p: Product):
        """Delete now, with an Undo in the message (safer and faster than 'Are you sure?')."""
        observations = self.ctx.products.observations(p.id)
        self.ctx.products.delete(p.id)
        self.window.changed()

        def undo():
            old_id = p.id
            p.id = None
            self.ctx.products.save(p)
            for o in observations:
                o.id, o.product_id = None, p.id
                self.ctx.products.add_observation(o)
            _ = old_id
            self.window.changed()
        name = p.name.replace("[SAMPLE] ", "")
        self.window.notify(f"Deleted “{name}”.", "Undo", undo)

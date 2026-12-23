"""My Products: everything you've entered (and sample data), with buttons to manage it."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QHBoxLayout, QHeaderView, QMessageBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from ..core.models import Product, source_label
from ..services.app_context import AppContext
from .common import SAMPLE_BG, SAMPLE_COLOR, DataBus, hint, local_time, money
from .product_dialogs import HistoryDialog, PriceDialog, ProductDialog


class ProductsTab(QWidget):
    HEADERS = ["Product", "Brand", "Category", "Store", "Size", "Latest price", "Price checks",
               "Last checked", "Source"]

    def __init__(self, ctx: AppContext, bus: DataBus, parent=None):
        super().__init__(parent)
        self.ctx, self.bus = ctx, bus
        layout = QVBoxLayout(self)
        layout.addWidget(hint("Add products from any store by hand. Each time you see a new price, use "
                              "'Record new price' so Deal Hunter builds a price history and can spot fake discounts. "
                              "(Automatic searching of real retailers starts in Phase 2.)"))
        row = QHBoxLayout()
        for label, slot in [("➕ Add product", self.add), ("💲 Record new price", self.record),
                            ("✏ Edit product", self.edit), ("📈 Price history", self.history),
                            ("🗑 Delete product", self.delete)]:
            b = QPushButton(label)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch()
        layout.addLayout(row)
        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setSortingEnabled(True)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.doubleClicked.connect(self.edit)
        layout.addWidget(self.table)
        bus.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        cur = self.ctx.currency
        products = self.ctx.products.list()
        history = self.ctx.products.all_observations()
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(products))
        for r, p in enumerate(products):
            obs = history.get(p.id, [])
            latest = obs[-1] if obs else None
            size = f"{p.quantity_amount:g} {p.quantity_unit}" if p.quantity_unit and p.quantity_amount else "—"
            values = [p.name, p.brand, p.category, p.retailer, size,
                      money(latest.price, cur) if latest else "—", str(len(obs)),
                      local_time(latest.observed_at) if latest else "—", source_label(p.source)]
            for c, v in enumerate(values):
                item = QTableWidgetItem(v)
                item.setData(Qt.ItemDataRole.UserRole, p.id)
                if p.is_sample:
                    item.setBackground(SAMPLE_BG)
                    if c in (0, 8):
                        item.setForeground(SAMPLE_COLOR)
                self.table.setItem(r, c, item)
        self.table.setSortingEnabled(True)

    def _selected(self) -> Product | None:
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        if item is None:
            QMessageBox.information(self, "Choose a product", "Click a product in the list first.")
            return None
        return self.ctx.products.get(item.data(Qt.ItemDataRole.UserRole))

    def add(self):
        if ProductDialog(self.ctx, None, self).exec():
            self.bus.changed.emit()

    def edit(self, *_):
        p = self._selected()
        if p and ProductDialog(self.ctx, p, self).exec():
            self.bus.changed.emit()

    def record(self):
        p = self._selected()
        if p and PriceDialog(self.ctx, p, self).exec():
            self.bus.changed.emit()

    def history(self):
        p = self._selected()
        if p:
            dialog = HistoryDialog(self.ctx, p, self)
            dialog.exec()
            if dialog.changed:
                self.bus.changed.emit()

    def delete(self):
        p = self._selected()
        if p and QMessageBox.question(self, "Delete product",
                                      f"Delete '{p.name}' and its whole price history?") \
                == QMessageBox.StandardButton.Yes:
            self.ctx.products.delete(p.id)
            self.bus.changed.emit()

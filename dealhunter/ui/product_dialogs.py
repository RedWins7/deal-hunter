"""
Dialogs for manual product entry:

    ProductDialog  - add or edit a product (the first price is entered here too)
    PriceDialog    - record a new price check for an existing product
    HistoryDialog  - see (and tidy up) a product's full price history
"""

from __future__ import annotations

from datetime import timezone

from PySide6.QtCore import QDateTime, Qt
from PySide6.QtWidgets import (QComboBox, QDateTimeEdit, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from ..core.models import CONDITIONS, SOURCE_MANUAL, PriceObservation, Product
from ..core.pricing import PricePoint, compute_stats, discount_pct
from ..core.quantity_parser import parse_quantity
from ..core.units import family_label
from ..services.app_context import AppContext
from .common import fit_to_screen, hint, local_time, money, money_spin, pct, set_spin_optional, spin_value_or_none

NO_UNIT = "(no size / can't compare)"


class PriceFields(QWidget):
    """The price boxes used both when adding a product and when recording a new price."""

    def __init__(self, currency: str, parent=None):
        super().__init__(parent)
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        self.price = money_spin(no_limit_text=None, currency=currency)
        self.reference = money_spin(no_limit_text="None given", currency=currency)
        self.shipping = money_spin(no_limit_text="Free", currency=currency)
        self.coupon = money_spin(no_limit_text="None", currency=currency)
        self.in_stock = QComboBox()
        self.in_stock.addItems(["Unknown", "Yes, in stock", "No, out of stock"])
        self.when = QDateTimeEdit(QDateTime.currentDateTime())
        self.when.setCalendarPopup(True)
        self.when.setDisplayFormat("yyyy-MM-dd HH:mm")
        self.discount_label = QLabel()
        self.discount_label.setStyleSheet("font-weight: bold;")
        form.addRow("Current price *", self.price)
        form.addRow("Original / 'was' price", self.reference)
        self.reference.setToolTip("The price the store says it used to be. Deal Hunter checks this claim "
                                  "against the prices it has actually seen.")
        form.addRow("Shipping cost", self.shipping)
        form.addRow("Coupon / extra savings", self.coupon)
        form.addRow("In stock?", self.in_stock)
        form.addRow("Date checked", self.when)
        form.addRow("Advertised discount", self.discount_label)
        for box in (self.price, self.reference):
            box.valueChanged.connect(self._update_discount)
        self._update_discount()

    def _update_discount(self):
        d = discount_pct(self.price.value(), spin_value_or_none(self.reference))
        self.discount_label.setText("—" if d is None else f"{d:.0f}% off")

    def observation(self, product_id: int) -> PriceObservation:
        stock = {0: None, 1: True, 2: False}[self.in_stock.currentIndex()]
        when = self.when.dateTime().toPython()
        when = when.astimezone(timezone.utc) if when.tzinfo else when.astimezone().astimezone(timezone.utc)
        return PriceObservation(
            product_id=product_id, price=self.price.value(),
            reference_price=spin_value_or_none(self.reference),
            shipping=spin_value_or_none(self.shipping) or 0.0,
            coupon=spin_value_or_none(self.coupon) or 0.0,
            in_stock=stock, observed_at=when.replace(microsecond=0), source=SOURCE_MANUAL)

    def fill_from(self, obs: PriceObservation | None):
        if obs is None:
            return
        self.price.setValue(obs.price)
        set_spin_optional(self.reference, obs.reference_price)
        set_spin_optional(self.shipping, obs.shipping or None)
        set_spin_optional(self.coupon, obs.coupon or None)
        self.in_stock.setCurrentIndex({None: 0, True: 1, False: 2}[obs.in_stock])


class ProductDialog(QDialog):
    def __init__(self, ctx: AppContext, product: Product | None = None, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.product = product
        self.setWindowTitle("Edit product" if product else "Add a product")
        fit_to_screen(self, 640, 880)
        cur = ctx.currency

        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        body = QWidget()
        layout = QVBoxLayout(body)
        scroll.setWidget(body)
        outer.addWidget(scroll)
        layout.addWidget(hint("Type in a product you found at any store. Fields marked * are required. "
                              "Everything you enter here is labelled 'Manual entry', never as retrieved data."))

        # --- Product details ---
        box = QGroupBox("Product")
        form = QFormLayout(box)
        self.name = QLineEdit()
        self.name.setPlaceholderText("e.g. Friskies Dry Cat Food 22 lb")
        self.brand = QLineEdit()
        self.category = self._editable_combo(ctx.products.distinct_values("category"),
                                             ["Pet Supplies", "Electronics", "Groceries", "Household",
                                              "Clothing", "Tools", "Furniture", "Office Supplies"])
        self.retailer = self._editable_combo(ctx.products.distinct_values("retailer"), [])
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://...")
        self.condition = QComboBox()
        self.condition.addItems(CONDITIONS)
        image_row = QHBoxLayout()
        self.image = QLineEdit()
        self.image.setPlaceholderText("optional: a picture file on your computer")
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse_image)
        image_row.addWidget(self.image)
        image_row.addWidget(browse)
        form.addRow("Product name *", self.name)
        form.addRow("Brand", self.brand)
        form.addRow("Category", self.category)
        form.addRow("Store / retailer *", self.retailer)
        form.addRow("Product link", self.url)
        form.addRow("Condition", self.condition)
        form.addRow("Image", image_row)
        layout.addWidget(box)

        # --- Package size ---
        box = QGroupBox("Package size (for unit prices)")
        form = QFormLayout(box)
        detect_row = QHBoxLayout()
        self.qty_text = QLineEdit()
        self.qty_text.setPlaceholderText("e.g. 24 x 5.5 oz   or   22 lb   or   12 rolls   or   2TB")
        detect = QPushButton("Detect size")
        detect.clicked.connect(self._detect)
        detect_row.addWidget(self.qty_text)
        detect_row.addWidget(detect)
        self.detect_result = hint("Tip: click 'Detect size' to read the size from the text or product name.")
        amount_row = QHBoxLayout()
        self.amount = QDoubleSpinBox()
        self.amount.setRange(0, 1_000_000)
        self.amount.setDecimals(3)
        self.unit = QComboBox()
        self.unit.addItem(NO_UNIT, None)
        for family in ctx.catalog.families():
            for u in ctx.catalog.units_in_family(family):
                self.unit.addItem(f"{u.key}  ({family_label(family)})", u.key)
        amount_row.addWidget(self.amount)
        amount_row.addWidget(self.unit)
        form.addRow("Size as written", detect_row)
        form.addRow("", self.detect_result)
        form.addRow("Total amount", amount_row)
        form.addRow("", hint("Leave the unit at 'no size' for things that can't be compared by size, "
                             "like a monitor or a chair."))
        layout.addWidget(box)

        # --- First price (new products only) ---
        self.price_fields = None
        if product is None:
            box = QGroupBox("Price")
            v = QVBoxLayout(box)
            self.price_fields = PriceFields(cur)
            v.addWidget(self.price_fields)
            v.addWidget(hint("The 'was' price is the store's claim. Deal Hunter checks it against the "
                             "prices it has actually seen."))
            layout.addWidget(box)

        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText("Notes (optional)")
        self.notes.setMaximumHeight(60)
        layout.addWidget(self.notes)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)

        if product:
            self._fill(product)

    @staticmethod
    def _editable_combo(existing: list[str], suggestions: list[str]) -> QComboBox:
        combo = QComboBox()
        combo.setEditable(True)
        items = list(dict.fromkeys(existing + suggestions))
        combo.addItems(items)
        combo.setCurrentText("")
        return combo

    def _browse_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a product picture", "",
                                              "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)")
        if path:
            self.image.setText(path)

    def _detect(self):
        text = self.qty_text.text().strip() or self.name.text()
        result = parse_quantity(text, self.ctx.catalog)
        if result is None:
            self.detect_result.setText("No size found. You can enter the amount and unit yourself, "
                                       "or leave it as 'no size'.")
            return
        self.amount.setValue(result.amount)
        idx = self.unit.findData(result.unit)
        if idx >= 0:
            self.unit.setCurrentIndex(idx)
        if not self.qty_text.text().strip():
            self.qty_text.setText(str(result))
        sure = {"high": "", "medium": " Please double-check it.", "low": " ⚠ Not sure, so please check it."}
        self.detect_result.setText(f"{result.explanation}.{sure[result.confidence]}")

    def _fill(self, p: Product):
        self.name.setText(p.name)
        self.brand.setText(p.brand)
        self.category.setCurrentText(p.category)
        self.retailer.setCurrentText(p.retailer)
        self.url.setText(p.url)
        self.condition.setCurrentText(p.condition)
        self.image.setText(p.image)
        self.qty_text.setText(p.quantity_text)
        self.amount.setValue(p.quantity_amount or 0)
        idx = self.unit.findData(p.quantity_unit)
        self.unit.setCurrentIndex(idx if idx >= 0 else 0)
        self.notes.setPlainText(p.notes)

    def _save(self):
        name = self.name.text().strip()
        retailer = self.retailer.currentText().strip()
        if not name or not retailer:
            QMessageBox.warning(self, "Missing information", "Please enter the product name and the store.")
            return
        if self.price_fields and self.price_fields.price.value() <= 0:
            QMessageBox.warning(self, "Missing price", "Please enter the current price.")
            return
        unit = self.unit.currentData()
        amount = self.amount.value() if unit else None
        if unit and not amount:
            QMessageBox.warning(self, "Missing amount",
                                "You picked a unit but the amount is 0. Enter the amount, or set the unit to 'no size'.")
            return
        p = self.product or Product(name=name)
        p.name, p.brand = name, self.brand.text().strip()
        p.category, p.retailer = self.category.currentText().strip(), retailer
        p.url, p.image = self.url.text().strip(), self.image.text().strip()
        p.condition, p.notes = self.condition.currentText(), self.notes.toPlainText().strip()
        p.quantity_text, p.quantity_amount, p.quantity_unit = self.qty_text.text().strip(), amount, unit
        self.ctx.products.save(p)
        if self.price_fields:
            self.ctx.products.add_observation(self.price_fields.observation(p.id))
        self.product = p
        self.accept()


class PriceDialog(QDialog):
    """Record a new price check. Every check is added to the history."""

    def __init__(self, ctx: AppContext, product: Product, parent=None):
        super().__init__(parent)
        self.ctx, self.product = ctx, product
        self.setWindowTitle("Record a new price")
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)
        title = QLabel(f"<b>{product.name}</b><br>{product.retailer}")
        title.setWordWrap(True)
        layout.addWidget(title)
        if product.is_sample:
            layout.addWidget(hint("⚠ This is a SAMPLE product. Prices you add to it are also marked as sample data."))
        layout.addWidget(hint("Each time you check the price, record it here. The more checks, the better "
                              "Deal Hunter can tell a real deal from a fake discount."))
        self.fields = PriceFields(ctx.currency)
        history = ctx.products.observations(product.id)
        self.fields.fill_from(history[-1] if history else None)
        layout.addWidget(self.fields)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _save(self):
        if self.fields.price.value() <= 0:
            QMessageBox.warning(self, "Missing price", "Please enter the price.")
            return
        obs = self.fields.observation(self.product.id)
        if self.product.is_sample:
            obs.source = "sample"
        self.ctx.products.add_observation(obs)
        self.accept()


class HistoryDialog(QDialog):
    def __init__(self, ctx: AppContext, product: Product, parent=None):
        super().__init__(parent)
        self.ctx, self.product = ctx, product
        self.changed = False
        self.setWindowTitle("Price history")
        self.resize(760, 460)
        layout = QVBoxLayout(self)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(self.summary)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["Date checked", "Price", "'Was' price", "Advertised discount",
                                              "Shipping", "Coupon", "Source"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self.table)
        row = QHBoxLayout()
        delete = QPushButton("Delete selected price check")
        delete.clicked.connect(self._delete)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        row.addWidget(delete)
        row.addStretch()
        row.addWidget(close)
        layout.addLayout(row)
        self._load()

    def _load(self):
        cur = self.ctx.currency
        obs = self.ctx.products.observations(self.product.id)
        self.obs = list(reversed(obs))         # newest first
        stats = compute_stats([PricePoint(o.observed_at, o.price) for o in obs])
        if stats.count:
            self.summary.setText(
                f"<b>{self.product.name}</b> at {self.product.retailer}<br>"
                f"Now <b>{money(stats.current, cur)}</b> · Previous {money(stats.previous, cur)} · "
                f"Lowest <b>{money(stats.lowest, cur)}</b> · Highest {money(stats.highest, cur)} · "
                f"Average {money(stats.average, cur)}<br>"
                f"Checked <b>{stats.count}</b> times over {stats.days_tracked} days · "
                f"last checked {local_time(stats.last_checked)}")
        else:
            self.summary.setText(f"<b>{self.product.name}</b>: no prices recorded.")
        self.table.setRowCount(len(self.obs))
        from ..core.models import source_label
        for r, o in enumerate(self.obs):
            values = [local_time(o.observed_at), money(o.price, cur), money(o.reference_price, cur),
                      pct(discount_pct(o.price, o.reference_price)),
                      "Free" if not o.shipping else money(o.shipping, cur),
                      money(o.coupon, cur) if o.coupon else "—", source_label(o.source)]
            for c, v in enumerate(values):
                self.table.setItem(r, c, QTableWidgetItem(v))

    def _delete(self):
        row = self.table.currentRow()
        if row < 0:
            return
        if len(self.obs) == 1:
            QMessageBox.information(self, "Can't delete", "A product needs at least one price. "
                                    "Delete the whole product instead if you no longer want it.")
            return
        if QMessageBox.question(self, "Delete price check", "Delete this price check from the history?") \
                == QMessageBox.StandardButton.Yes:
            self.ctx.products.delete_observation(self.obs[row].id)
            self.changed = True
            self._load()

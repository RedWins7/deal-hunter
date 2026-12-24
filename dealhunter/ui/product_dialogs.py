"""
Windows for entering data by hand:

    ProductDialog  - add or edit a product (a new product's first price is entered here)
    PriceDialog    - record a new price check
    HistoryDialog  - a product's price chart and full price history

Design notes: required fields are few and marked; mistakes are explained next
to the field (not in a pop-up); the size is detected automatically as you type;
the discount and "change since last time" update live.
"""

from __future__ import annotations

import math
from datetime import timezone

from PySide6.QtCore import QDateTime, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDateTimeEdit, QDialog, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QPlainTextEdit, QScrollArea, QSizePolicy, QTableWidget, QTableWidgetItem, QToolTip,
                               QVBoxLayout, QWidget)

from ..core.models import CONDITIONS, SOURCE_MANUAL, PriceObservation, Product, source_label
from ..core.pricing import PricePoint, compute_stats, discount_pct
from ..core.quantity_parser import parse_quantity
from ..core.units import family_label
from . import theme
from .common import (fit_to_screen, friendly_time, money, money_spin, pct, set_spin_optional,
                     spin_value_or_none)
from .widgets import Card, Collapsible, StatCard, align_forms, widen_to_fit, button, label, repolish

NO_UNIT = "No size (can't compare)"
CATEGORY_SUGGESTIONS = ["Pet Supplies", "Electronics", "Groceries", "Household", "Clothing", "Tools", "Furniture",
                        "Office Supplies", "Health & Beauty", "Baby", "Toys"]


def _form() -> QFormLayout:
    form = QFormLayout()
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    form.setHorizontalSpacing(18)
    form.setVerticalSpacing(10)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    return form


def _set_error(field: QWidget, error_label: QLabel, text: str):
    field.setProperty("invalid", "true" if text else "false")
    repolish(field)
    error_label.setText(text)
    error_label.setVisible(bool(text))


def _field_with_error(field: QWidget) -> tuple[QWidget, QLabel]:
    host = QWidget()
    v = QVBoxLayout(host)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(4)
    v.addWidget(field)
    err = label("", "error")
    err.hide()
    v.addWidget(err)
    return host, err


class DialogShell(QDialog):
    """A dialog with a scrolling body and a fixed footer of buttons."""

    def __init__(self, title: str, parent=None, width: int = 580, height: int = 680):
        super().__init__(parent)
        self.setWindowTitle(title)
        fit_to_screen(self, width, height)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        self.body = QVBoxLayout(body)
        self.body.setContentsMargins(28, 22, 28, 14)
        self.body.setSpacing(14)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        self._scroll = scroll
        footer = QWidget()
        footer.setObjectName("DialogFooter")
        t = theme.current()
        footer.setStyleSheet(f"#DialogFooter {{ background: {t.surface}; border-top: 1px solid {t.border}; }}")
        self.footer = QHBoxLayout(footer)
        self.footer.setContentsMargins(28, 12, 28, 12)
        self.footer.setSpacing(8)
        self.footer.addStretch(1)
        outer.addWidget(footer)
        self.body.addWidget(label(title, "title"))

    def showEvent(self, event):
        align_forms(self)
        widen_to_fit(self, self._scroll)
        super().showEvent(event)

    def add_buttons(self, save_text: str, on_save):
        self.footer.addWidget(button("Cancel", slot=self.reject))
        save = button(save_text, "primary", slot=on_save)
        save.setDefault(True)
        save.setAutoDefault(True)
        self.footer.addWidget(save)
        return save


# ------------------------------------------------------------------ price fields
class PriceFields(QWidget):
    """The price boxes used both when adding a product and when recording a new price."""

    def __init__(self, currency: str, previous: PriceObservation | None = None, parent=None):
        super().__init__(parent)
        self.currency = currency
        self.previous = previous
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)
        form = _form()
        self.price = money_spin(no_limit_text=None, currency=currency)
        self.price.setToolTip("The price on the shelf or page right now, before shipping and coupons")
        self.reference = money_spin(no_limit_text="None given", currency=currency)
        self.reference.setToolTip("The original price the store says it used to be. Deal Hunter checks this "
                                  "claim against prices it has actually seen.")
        self.shipping = money_spin(no_limit_text="Free", currency=currency)
        self.coupon = money_spin(no_limit_text="None", currency=currency)
        self.coupon.setToolTip("Extra savings: a coupon, promo code or rebate")
        self.in_stock = QComboBox()
        self.in_stock.addItems(["Not sure", "In stock", "Out of stock"])
        self.when = QDateTimeEdit(QDateTime.currentDateTime())
        self.when.setCalendarPopup(True)
        self.when.setDisplayFormat("MMM d, yyyy  h:mm AP")
        price_host, self.price_error = _field_with_error(self.price)
        form.addRow("Price", price_host)
        form.addRow("“Was” price", self.reference)
        col.addLayout(form)

        self.summary = QLabel()
        self.summary.setTextFormat(Qt.TextFormat.RichText)
        self.summary.setWordWrap(True)
        col.addWidget(self.summary)

        extra = QWidget()
        f2 = _form()
        extra.setLayout(f2)
        f2.setContentsMargins(0, 0, 0, 0)
        f2.addRow("Shipping", self.shipping)
        f2.addRow("Coupon", self.coupon)
        f2.addRow("In stock?", self.in_stock)
        f2.addRow("Checked on", self.when)
        col.addWidget(Collapsible("Shipping, coupon and date", extra, expanded=False))
        self.extra = extra

        for box in (self.price, self.reference, self.shipping, self.coupon):
            box.valueChanged.connect(self._update_summary)
        self.price.valueChanged.connect(lambda: _set_error(self.price, self.price_error, ""))
        self._update_summary()

    def total(self) -> float:
        return max(0.0, self.price.value() + (spin_value_or_none(self.shipping) or 0) -
                   (spin_value_or_none(self.coupon) or 0))

    def _update_summary(self):
        t = theme.current()
        cur = self.currency
        parts = []
        if self.price.value() > 0:
            parts.append(f"You pay <b>{money(self.total(), cur)}</b>")
            d = discount_pct(self.price.value(), spin_value_or_none(self.reference))
            if d is not None and d > 0:
                parts.append(f"store says <b>{d:.0f}% off</b>")
            if self.previous is not None:
                prev_total = max(0.0, self.previous.price + (self.previous.shipping or 0) - (self.previous.coupon or 0))
                diff = self.total() - prev_total
                if abs(diff) >= 0.005:
                    color = t.primary_text if diff < 0 else t.danger
                    word = "less" if diff < 0 else "more"
                    parts.append(f"<span style='color:{color}'><b>{money(abs(diff), cur)} {word}</b></span> "
                                 f"than last time")
                else:
                    parts.append("same as last time")
        self.summary.setText(" · ".join(parts) if parts else
                             f"<span style='color:{t.text_subtle}'>Enter the price to see the total.</span>")

    def validate(self) -> bool:
        if self.price.value() <= 0:
            _set_error(self.price, self.price_error, "Enter the price.")
            self.price.setFocus()
            self.price.selectAll()
            return False
        return True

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
        self._update_summary()


# ------------------------------------------------------------------ product
class ProductDialog(DialogShell):
    def __init__(self, ctx, product: Product | None = None, parent=None):
        super().__init__("Edit product" if product else "Add a product", parent, 600, 760)
        self.ctx = ctx
        self.product = product
        self._size_touched = False
        cur = ctx.currency

        # --- Product ---
        self.body.addWidget(label("Product", "section"))
        form = _form()
        self.name = QLineEdit()
        self.name.setPlaceholderText("e.g. Friskies Dry Cat Food 22 lb")
        name_host, self.name_error = _field_with_error(self.name)
        self.retailer = self._editable_combo(ctx.products.distinct_values("retailer"), [], "e.g. Walmart")
        store_host, self.store_error = _field_with_error(self.retailer)
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://… (optional)")
        self.brand = QLineEdit()
        self.brand.setPlaceholderText("Optional")
        self.category = self._editable_combo(ctx.products.distinct_values("category"), CATEGORY_SUGGESTIONS,
                                             "Optional, e.g. Pet Supplies")
        form.addRow("Name", name_host)
        form.addRow("Store", store_host)
        form.addRow("Link", self.url)
        form.addRow("Brand", self.brand)
        form.addRow("Category", self.category)
        self.body.addLayout(form)

        # --- Size ---
        self.body.addWidget(label("Size", "section"))
        form = _form()
        self.qty_text = QLineEdit()
        self.qty_text.setPlaceholderText("e.g. 24 x 5.5 oz, 22 lb, 12 rolls, 2TB")
        self.qty_text.setToolTip("Type the size as written on the package. Deal Hunter reads it for you.\n"
                                 "Leave empty for things you can't compare by size, like a chair.")
        self.detect_result = label("", "caption", wrap=True)
        size_host = QWidget()
        sv = QVBoxLayout(size_host)
        sv.setContentsMargins(0, 0, 0, 0)
        sv.setSpacing(4)
        sv.addWidget(self.qty_text)
        sv.addWidget(self.detect_result)
        amount_row = QHBoxLayout()
        amount_row.setSpacing(8)
        self.amount = QDoubleSpinBox()
        self.amount.setRange(0, 1_000_000)
        self.amount.setDecimals(3)
        self.unit = QComboBox()
        self.unit.addItem(NO_UNIT, None)
        for family in ctx.catalog.families():
            for u in ctx.catalog.units_in_family(family):
                self.unit.addItem(u.key, u.key)
                self.unit.setItemData(self.unit.count() - 1, family_label(family), Qt.ItemDataRole.ToolTipRole)
        amount_row.addWidget(self.amount, 1)
        amount_row.addWidget(self.unit, 1)
        amount_host = QWidget()
        amount_host.setLayout(amount_row)
        amount_row.setContentsMargins(0, 0, 0, 0)
        amount_wrap, self.amount_error = _field_with_error(amount_host)
        form.addRow("Package size", size_host)
        form.addRow("Total amount", amount_wrap)
        self.body.addLayout(form)

        # --- First price ---
        self.price_fields = None
        if product is None:
            self.body.addWidget(label("Price today", "section"))
            self.price_fields = PriceFields(cur)
            self.body.addWidget(self.price_fields)

        # --- Optional extras ---
        extra = QWidget()
        f3 = _form()
        extra.setLayout(f3)
        f3.setContentsMargins(0, 0, 0, 0)
        self.condition = QComboBox()
        self.condition.addItems(CONDITIONS)
        image_row = QHBoxLayout()
        self.image = QLineEdit()
        self.image.setPlaceholderText("A picture file on your computer")
        image_row.addWidget(self.image, 1)
        image_row.addWidget(button("Browse…", slot=self._browse_image))
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText("Anything you want to remember")
        self.notes.setFixedHeight(64)
        f3.addRow("Condition", self.condition)
        f3.addRow("Picture", image_row)
        f3.addRow("Notes", self.notes)
        self.body.addWidget(Collapsible("Condition, picture and notes", extra, expanded=bool(product and
                                        (product.notes or product.image or product.condition != "New"))))
        self.body.addStretch(1)
        self.add_buttons("Save product" if product else "Add product", self._save)

        self.qty_text.textChanged.connect(self._auto_detect)
        self.name.textChanged.connect(self._auto_detect)
        self.amount.valueChanged.connect(self._touched)
        self.unit.activated.connect(self._touched)
        self.name.textChanged.connect(lambda: _set_error(self.name, self.name_error, ""))
        self.retailer.currentTextChanged.connect(lambda: _set_error(self.retailer, self.store_error, ""))
        self.unit.currentIndexChanged.connect(lambda: _set_error(self.amount, self.amount_error, ""))

        if product:
            self._fill(product)
            self._size_touched = True
        self.name.setFocus()

    @staticmethod
    def _editable_combo(existing: list[str], suggestions: list[str], placeholder: str) -> QComboBox:
        combo = QComboBox()
        combo.setEditable(True)
        combo.addItems(list(dict.fromkeys(existing + suggestions)))
        combo.setCurrentText("")
        combo.lineEdit().setPlaceholderText(placeholder)
        combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        return combo

    def _browse_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a product picture", "",
                                              "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)")
        if path:
            self.image.setText(path)

    def _touched(self, *_):
        if not getattr(self, "_filling", False):
            self._size_touched = True

    def _auto_detect(self):
        """Read the size from the size box (or the product name) as the user types."""
        text = self.qty_text.text().strip() or self.name.text()
        result = parse_quantity(text, self.ctx.catalog) if text.strip() else None
        if result is None:
            self.detect_result.setText("" if not self.qty_text.text().strip() else
                                       "Couldn't read a size. Enter the amount and unit below.")
            return
        sure = {"high": "", "medium": " Please check.", "low": " Not sure; please check."}[result.confidence]
        source = "" if self.qty_text.text().strip() else " (from the name)"
        if self._size_touched:
            self.detect_result.setText(f"Detected {result.amount:g} {result.unit}{source}.{sure}")
            return
        self._filling = True
        self.amount.setValue(result.amount)
        idx = self.unit.findData(result.unit)
        if idx >= 0:
            self.unit.setCurrentIndex(idx)
        self._filling = False
        self.detect_result.setText(f"✓ {result.explanation}{source}.{sure}")

    def _fill(self, p: Product):
        self._filling = True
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
        self._filling = False

    def _save(self):
        name = self.name.text().strip()
        retailer = self.retailer.currentText().strip()
        first_bad = None
        if not name:
            _set_error(self.name, self.name_error, "Enter the product name.")
            first_bad = first_bad or self.name
        if not retailer:
            _set_error(self.retailer, self.store_error, "Enter the store.")
            first_bad = first_bad or self.retailer
        unit = self.unit.currentData()
        amount = self.amount.value() if unit else None
        if unit and not amount:
            _set_error(self.amount, self.amount_error, "Enter the amount, or choose “No size”.")
            first_bad = first_bad or self.amount
        if self.price_fields and not self.price_fields.validate():
            first_bad = first_bad or self.price_fields.price
        if first_bad is not None:
            first_bad.setFocus()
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


# ------------------------------------------------------------------ new price
class PriceDialog(DialogShell):
    """Record a new price check. Every check is added to the history."""

    def __init__(self, ctx, product: Product, parent=None):
        super().__init__("Record a new price", parent, 520, 520)
        self.ctx, self.product = ctx, product
        history = ctx.products.observations(product.id)
        last = history[-1] if history else None
        head = label(f"<b>{product.name.replace('[SAMPLE] ', '')}</b>", None, wrap=True)
        head.setTextFormat(Qt.TextFormat.RichText)
        self.body.addWidget(head)
        sub = product.retailer + (f"  ·  last {money(last.price, ctx.currency)}, {friendly_time(last.observed_at)}"
                                  if last else "")
        self.body.addWidget(label(sub, "caption"))
        if product.is_sample:
            self.body.addWidget(label("SAMPLE product · prices you add are marked SAMPLE too", "pillWarning"),
                                0, Qt.AlignmentFlag.AlignLeft)
        self.fields = PriceFields(ctx.currency, previous=last)
        self.fields.fill_from(last)
        self.body.addWidget(self.fields)
        self.body.addStretch(1)
        self.add_buttons("Save price", self._save)
        self.fields.price.setFocus()
        self.fields.price.selectAll()

    def _save(self):
        if not self.fields.validate():
            return
        obs = self.fields.observation(self.product.id)
        if self.product.is_sample:
            obs.source = "sample"
        self.ctx.products.add_observation(obs)
        self.accept()


# ------------------------------------------------------------------ history
def _nice_step(raw: float) -> float:
    """Round a gridline step to 1, 2, 2.5 or 5 times a power of ten ($10, $25, $50...)."""
    if raw <= 0:
        return 1.0
    power = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * power:
            return m * power
    return 10 * power


class PriceChart(QWidget):
    """
    A single-series line chart of the total price over time.
    2px line, 8px points, faint gridlines, the lowest and the latest price labelled,
    and a hover tooltip. The table under it lists every value (the text alternative).
    """

    def __init__(self, points: list[tuple], currency: str, parent=None):
        super().__init__(parent)
        self.points = points            # [(datetime, total)]
        self.currency = currency
        self.setMinimumHeight(200)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._xy: list[QPointF] = []
        self._hover = -1

    def _geometry(self):
        fm = QFontMetrics(self.font())
        left = fm.horizontalAdvance(money(max(v for _, v in self.points) * 1.1, self.currency)) + 14
        return QRectF(left, 18, self.width() - left - 24, self.height() - 18 - fm.height() - 14)

    def paintEvent(self, event):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if len(self.points) < 2:
            p.setPen(QColor(t.text_subtle))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       "Record the price again on another day to see a chart.")
            return
        rect = self._geometry()
        values = [v for _, v in self.points]
        lo, hi = min(values), max(values)
        step = _nice_step(((hi - lo) or max(hi * 0.2, 1)) / 3)
        y_min = max(0.0, math.floor(lo / step) * step - (step if lo - math.floor(lo / step) * step < step * 0.2 else 0))
        y_max = math.ceil(hi / step) * step + (step if math.ceil(hi / step) * step - hi < step * 0.2 else 0)
        ticks = int(round((y_max - y_min) / step))
        times = [d.timestamp() for d, _ in self.points]
        t0, t1 = times[0], times[-1]
        span = (t1 - t0) or 1

        def to_xy(ts, v):
            return QPointF(rect.left() + (ts - t0) / span * rect.width(),
                           rect.bottom() - (v - y_min) / (y_max - y_min) * rect.height())

        # gridlines + y labels (recessive)
        small = QFont(self.font())
        small.setPointSizeF(self.font().pointSizeF() * 0.9)
        p.setFont(small)
        fm = QFontMetrics(small)
        for i in range(ticks + 1):
            v = y_min + step * i
            y = rect.bottom() - rect.height() * i / ticks
            p.setPen(QPen(QColor(t.border), 1))
            p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            p.setPen(QColor(t.text_subtle))
            text = f"{self.currency}{v:,.0f}" if step >= 1 else money(v, self.currency)
            p.drawText(QRectF(0, y - fm.height() / 2, rect.left() - 8, fm.height()),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, text)
        # x labels: first and last date
        p.drawText(QRectF(rect.left(), rect.bottom() + 6, 160, fm.height()), Qt.AlignmentFlag.AlignLeft,
                   self.points[0][0].astimezone().strftime("%b %d"))
        p.drawText(QRectF(rect.right() - 160, rect.bottom() + 6, 160, fm.height()), Qt.AlignmentFlag.AlignRight,
                   self.points[-1][0].astimezone().strftime("%b %d"))

        self._xy = [to_xy(ts, v) for ts, v in zip(times, values)]
        # line (step-free straight segments) + soft area
        path = QPainterPath(self._xy[0])
        for pt in self._xy[1:]:
            path.lineTo(pt)
        area = QPainterPath(path)
        area.lineTo(QPointF(self._xy[-1].x(), rect.bottom()))
        area.lineTo(QPointF(self._xy[0].x(), rect.bottom()))
        area.closeSubpath()
        fill = QColor(t.primary)
        fill.setAlpha(28)
        p.fillPath(area, fill)
        p.setPen(QPen(QColor(t.primary), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(path)
        # points with a surface ring
        for i, pt in enumerate(self._xy):
            r = 5.5 if i == self._hover else 4
            p.setPen(QPen(QColor(t.surface), 2))
            p.setBrush(QColor(t.primary))
            p.drawEllipse(pt, r, r)
        # direct labels: lowest and latest
        low_i = values.index(lo)
        p.setFont(QFont(self.font().family(), int(self.font().pointSize()), QFont.Weight.DemiBold))
        p.setPen(QColor(t.text))
        labelled = {len(values) - 1: f"Now {money(values[-1], self.currency)}"}
        if low_i != len(values) - 1:
            labelled[low_i] = f"Lowest {money(lo, self.currency)}"
        fm2 = QFontMetrics(p.font())
        for i, text in labelled.items():
            pt = self._xy[i]
            w = fm2.horizontalAdvance(text)
            x = min(max(pt.x() - w / 2, rect.left()), rect.right() - w)
            below = i == low_i and i != len(values) - 1
            y = pt.y() + 10 if below else pt.y() - fm2.height() - 8
            y = min(max(y, 0), rect.bottom() - fm2.height())
            p.drawText(QRectF(x, y, w + 2, fm2.height()), Qt.AlignmentFlag.AlignLeft, text)
        # hover crosshair
        if 0 <= self._hover < len(self._xy):
            p.setPen(QPen(QColor(t.border_strong), 1, Qt.PenStyle.DashLine))
            x = self._xy[self._hover].x()
            p.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))

    def mouseMoveEvent(self, event):
        if not self._xy:
            return
        x = event.position().x()
        i = min(range(len(self._xy)), key=lambda k: abs(self._xy[k].x() - x))
        if i != self._hover:
            self._hover = i
            self.update()
        d, v = self.points[i]
        QToolTip.showText(event.globalPosition().toPoint(),
                          f"{d.astimezone():%b %d, %Y}\n{money(v, self.currency)}", self)

    def leaveEvent(self, event):
        self._hover = -1
        self.update()


class HistoryDialog(QDialog):
    def __init__(self, ctx, product: Product, parent=None):
        super().__init__(parent)
        self.ctx, self.product = ctx, product
        self.changed = False
        self.setWindowTitle("Price history")
        fit_to_screen(self, 820, 680)
        self.col = QVBoxLayout(self)
        self.col.setContentsMargins(28, 22, 28, 18)
        self.col.setSpacing(14)
        self.col.addWidget(label(product.name.replace("[SAMPLE] ", ""), "title"))
        self.col.addWidget(label(product.retailer + ("  ·  SAMPLE (made-up prices)" if product.is_sample else ""),
                                 "subtitle"))
        self.cards = QHBoxLayout()
        self.cards.setSpacing(12)
        self.col.addLayout(self.cards)
        self.chart_card = Card(padding=12)
        self.col.addWidget(self.chart_card, 3)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Checked", "You pay", "Price", "“Was” price", "Store's discount",
                                              "Source"])
        self.table.horizontalHeaderItem(1).setToolTip("Price + shipping − coupons")
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setHighlightSections(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(38)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.itemSelectionChanged.connect(lambda: self.delete_btn.setEnabled(bool(self.table.selectedItems())))
        self.col.addWidget(self.table, 2)
        row = QHBoxLayout()
        self.delete_btn = button("Delete selected check", "danger", "trash", slot=self._delete)
        self.delete_btn.setEnabled(False)
        row.addWidget(self.delete_btn)
        self.message = label("", "caption")
        row.addWidget(self.message, 1)
        close = button("Close", "primary", slot=self.accept)
        close.setDefault(True)
        row.addWidget(close)
        self.col.addLayout(row)
        self._load()

    def _load(self):
        cur = self.ctx.currency
        obs = self.ctx.products.observations(self.product.id)
        self.obs = list(reversed(obs))         # newest first in the table
        totals = [(o.observed_at, max(0.0, o.price + (o.shipping or 0) - (o.coupon or 0))) for o in obs]
        stats = compute_stats([PricePoint(d, v) for d, v in totals])
        while self.cards.count():
            item = self.cards.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for title, value, caption in [
            ("Now", money(stats.current, cur), friendly_time(stats.last_checked)),
            ("Lowest", money(stats.lowest, cur), "best price seen"),
            ("Usual", money(stats.median if hasattr(stats, "median") else stats.average, cur), "typical price"),
            ("Checks", str(stats.count), f"over {stats.days_tracked} day{'s' if stats.days_tracked != 1 else ''}"),
        ]:
            card = StatCard(title, caption)
            card.setProperty("clickable", "false")
            card.setCursor(Qt.CursorShape.ArrowCursor)
            card.set(value)
            self.cards.addWidget(card, 1)
        while self.chart_card.body.count():
            item = self.chart_card.body.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        chart = PriceChart(totals, cur)
        if len(totals) < 2:
            chart.setMinimumHeight(60)
            chart.setMaximumHeight(60)
        self.chart_card.body.addWidget(chart)
        self.col.setStretchFactor(self.chart_card, 3 if len(totals) >= 2 else 0)
        self.table.setRowCount(len(self.obs))
        for r, o in enumerate(self.obs):
            paid = max(0.0, o.price + (o.shipping or 0) - (o.coupon or 0))
            values = [o.observed_at.astimezone().strftime("%b %d, %Y  %I:%M %p"), money(paid, cur),
                      money(o.price, cur), money(o.reference_price, cur),
                      pct(discount_pct(o.price, o.reference_price)),
                      "SAMPLE" if o.source == "sample" else source_label(o.source)]
            extras = []
            if o.shipping:
                extras.append(f"+ {money(o.shipping, cur)} shipping")
            if o.coupon:
                extras.append(f"− {money(o.coupon, cur)} coupon")
            for c, v in enumerate(values):
                item = QTableWidgetItem(v)
                if c == 1 and extras:
                    item.setToolTip(f"{money(o.price, cur)} " + " ".join(extras))
                if c == 1:
                    f = item.font()
                    f.setBold(True)
                    item.setFont(f)
                self.table.setItem(r, c, item)
        self.delete_btn.setEnabled(False)

    def _delete(self):
        row = self.table.currentRow()
        if row < 0:
            return
        if len(self.obs) == 1:
            self.message.setText("A product needs at least one price. Delete the product instead.")
            return
        self.ctx.products.delete_observation(self.obs[row].id)
        self.changed = True
        self.message.setText("Price check deleted.")
        self._load()


_unused = (QGridLayout,)

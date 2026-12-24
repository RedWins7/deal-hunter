"""
Reusable interface components, so every screen looks and behaves the same
(consistency is one of the strongest predictors of usability).
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import (QEasingCurve, QModelIndex, QPoint, QPropertyAnimation, QRect, QRectF, QSize, Qt,
                            QTimer, Property, Signal)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel,
                               QLayout,
                               QPushButton, QSizePolicy, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
                               QToolButton, QVBoxLayout, QWidget)

from . import icons, theme


# ---------------------------------------------------------------- helpers
def repolish(widget: QWidget) -> None:
    """Re-apply the stylesheet after changing a styling property."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def label(text: str = "", role: str | None = None, wrap: bool = False) -> QLabel:
    lab = QLabel(text)
    if role:
        lab.setProperty("role", role)
    lab.setWordWrap(wrap)
    if role and role.startswith("pill"):
        lab.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum)
    if wrap:
        lab.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
    return lab


def button(text: str, variant: str | None = None, icon_name: str | None = None,
           tooltip: str | None = None, slot: Callable | None = None) -> QPushButton:
    """variant: None (secondary), 'primary', 'danger', 'ghost', 'link', 'chip'."""
    b = QPushButton(text)
    if variant:
        b.setProperty("variant", variant)
    if icon_name:
        t = theme.current()
        color = t.on_primary if variant == "primary" else (t.danger if variant == "danger" else t.text_muted)
        b.setIcon(icons.icon(icon_name, color))
        b.setIconSize(QSize(16, 16))
    if tooltip:
        b.setToolTip(tooltip)
    if not text and tooltip:
        b.setAccessibleName(tooltip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if slot:
        b.clicked.connect(slot)
    return b


def icon_button(icon_name: str, tooltip: str, slot: Callable | None = None) -> QToolButton:
    b = QToolButton()
    b.setProperty("variant", "ghost")
    b.setIcon(icons.icon(icon_name, theme.current().text_muted))
    b.setIconSize(QSize(18, 18))
    b.setToolTip(tooltip)
    b.setAccessibleName(tooltip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setProperty("iconOnly", "true")
    b.setFixedSize(34, 34)
    if slot:
        b.clicked.connect(slot)
    return b


def shortcut(keys, parent: QWidget, slot: Callable):
    """A keyboard shortcut that only works while that page/widget has focus."""
    from PySide6.QtGui import QKeySequence, QShortcut
    sc = QShortcut(QKeySequence(keys), parent)
    sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    sc.activated.connect(slot)
    return sc


def align_forms(root: QWidget) -> None:
    """Give every form inside a window the same label width, so fields line up across sections."""
    from PySide6.QtWidgets import QFormLayout
    forms = root.findChildren(QFormLayout)
    labels = []
    for form in forms:
        for row in range(form.rowCount()):
            item = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
            if item is not None and isinstance(item.widget(), QLabel):
                labels.append(item.widget())
    if labels:
        width = max(lab.sizeHint().width() for lab in labels)
        for lab in labels:
            lab.setMinimumWidth(width)


def widen_to_fit(dialog: QWidget, scroll) -> None:
    """If a dialog's contents need more width than it has, widen it (up to the screen) so nothing is cut off."""
    body = scroll.widget()
    if body is None:
        return
    needed = body.minimumSizeHint().width() + scroll.verticalScrollBar().sizeHint().width() + 4
    have = scroll.viewport().width() if scroll.isVisible() else dialog.width()
    if needed > have:
        screen = dialog.screen().availableGeometry() if dialog.screen() else None
        limit = screen.width() - 40 if screen else needed
        dialog.resize(min(dialog.width() + needed - have, limit), dialog.height())


def replace_scroll_widget(scroll, widget: QWidget) -> None:
    """
    Put a new widget in a scroll area. The old one is removed later, not immediately:
    it may be the very button or switch whose click caused this refresh.
    """
    old = scroll.takeWidget()
    scroll.setWidget(widget)
    if old is not None:
        old.hide()
        old.deleteLater()


def divider() -> QFrame:
    line = QFrame()
    line.setProperty("role", "divider")
    return line


class FlowLayout(QLayout):
    """Lays widgets out left to right and wraps to the next line when out of room."""

    def __init__(self, parent=None, spacing: int = 6):
        super().__init__(parent)
        self._items = []
        self._spacing = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _do_layout(self, rect, test_only):
        x, y, line = rect.x(), rect.y(), 0
        for item in self._items:
            hint = item.sizeHint()
            if x + hint.width() > rect.right() + 1 and line > 0:
                x, y, line = rect.x(), y + line + self._spacing, 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._spacing
            line = max(line, hint.height())
        return y + line - rect.y()


class Card(QFrame):
    """A white panel with a border and rounded corners."""
    clicked = Signal()

    def __init__(self, parent=None, padding: int = 16, spacing: int = 10, clickable: bool = False):
        super().__init__(parent)
        self.setProperty("role", "card")
        self.setProperty("clickable", "true" if clickable else "false")
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(padding, padding, padding, padding)
        self.body.setSpacing(spacing)

    def mouseReleaseEvent(self, event):
        # Finish Qt's own handling first: the click may open a window whose result rebuilds
        # (and removes) this card, so nothing may touch the card after clicked is emitted.
        super().mouseReleaseEvent(event)
        if self.property("clickable") == "true" and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()


class PageHeader(QWidget):
    """Page title, one-line explanation, and the page's main actions on the right."""

    def __init__(self, title: str, subtitle: str = "", parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        text = QVBoxLayout()
        text.setSpacing(2)
        self.title = label(title, "title")
        self.subtitle = label(subtitle, "subtitle", wrap=True)
        text.addWidget(self.title)
        text.addWidget(self.subtitle)
        row.addLayout(text, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        row.addLayout(self.actions)

    def add_action(self, widget: QWidget) -> QWidget:
        self.actions.addWidget(widget, 0, Qt.AlignmentFlag.AlignTop)
        return widget


class ToggleSwitch(QAbstractButton):
    """An on/off switch: clearer than a checkbox for things that take effect immediately."""

    def __init__(self, checked: bool = False, accessible_name: str = "", parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedSize(44, 26)
        self._offset = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"offset", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)
        if accessible_name:
            self.setAccessibleName(accessible_name)

    def _get_offset(self):
        return self._offset

    def _set_offset(self, value):
        self._offset = value
        self.update()

    offset = Property(float, _get_offset, _set_offset)

    def _animate(self, on: bool):
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def setChecked(self, on: bool):        # noqa: N802 (Qt naming)
        super().setChecked(on)
        self._offset = 1.0 if on else 0.0
        self.update()

    def sizeHint(self):
        return QSize(44, 26)

    def paintEvent(self, event):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QRectF(1, 3, 42, 20)
        on_color, off_color = QColor(t.primary), QColor(t.border_strong)
        color = QColor(
            int(off_color.red() + (on_color.red() - off_color.red()) * self._offset),
            int(off_color.green() + (on_color.green() - off_color.green()) * self._offset),
            int(off_color.blue() + (on_color.blue() - off_color.blue()) * self._offset))
        if not self.isEnabled():
            color.setAlpha(110)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(track, 10, 10)
        x = 3 + self._offset * 22
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(x, 5, 16, 16))
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(t.focus), 2))
            p.drawRoundedRect(QRectF(1, 2, 42, 22), 11, 11)


class StatCard(Card):
    """A big number with a label. Clicking it applies a matching filter."""

    def __init__(self, title: str, caption: str = "", parent=None):
        super().__init__(parent, padding=14, spacing=2, clickable=True)
        self.title = label(title.upper(), "statLabel")
        self.value = label("—", "statValue")
        self.caption = label(caption, "caption", wrap=True)
        self.body.addWidget(self.title)
        self.body.addWidget(self.value)
        self.body.addWidget(self.caption)
        self.setMinimumWidth(170)

    def set(self, value: str, caption: str | None = None, tooltip: str | None = None):
        self.value.setText(value)
        if caption is not None:
            self.caption.setText(caption)
        if tooltip is not None:
            self.setToolTip(tooltip)

    def set_active(self, on: bool):
        t = theme.current()
        self.setStyleSheet(f"StatCard {{ border: 2px solid {t.primary}; background: {t.primary_soft}; }}" if on else "")


class ChipGroup(QWidget):
    """A row of mutually exclusive chips (fewer, faster choices than a drop-down)."""
    changed = Signal(object)

    def __init__(self, options: list[tuple[str, object]], parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.values: list[object] = []
        for i, (text, value) in enumerate(options):
            b = button(text, "chip")
            b.setCheckable(True)
            self.group.addButton(b, i)
            self.values.append(value)
            row.addWidget(b)
        self.group.buttons()[0].setChecked(True)
        self.group.idClicked.connect(lambda i: self.changed.emit(self.values[i]))

    def value(self):
        return self.values[self.group.checkedId()]

    def set_value(self, value):
        if value in self.values:
            self.group.button(self.values.index(value)).setChecked(True)


class EmptyState(QWidget):
    """Shown instead of an empty table: says what's going on and what to do next."""

    def __init__(self, icon_name: str, title: str, text: str = "", parent=None):
        super().__init__(parent)
        col = QVBoxLayout(self)
        col.setContentsMargins(24, 48, 24, 48)
        col.setSpacing(10)
        col.addStretch(1)
        self.icon = QLabel()
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_name = icon_name
        self.title = label(title, "section")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text = label(text, "subtitle", wrap=True)
        self.text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        self.actions.addStretch(1)
        self.actions_end = QHBoxLayout()
        col.addWidget(self.icon)
        col.addWidget(self.title)
        col.addWidget(self.text)
        col.addSpacing(6)
        col.addLayout(self.actions)
        col.addStretch(2)
        self.refresh_icon()

    def refresh_icon(self):
        self.icon.setPixmap(icons.pixmap(self.icon_name, theme.current().text_subtle, 40))

    def set_text(self, title: str, text: str):
        self.title.setText(title)
        self.text.setText(text)
        self._fit_text()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_text()

    def _fit_text(self):
        """Wrapped text: reserve the height it really needs, so no line is cut off."""
        w = max(120, self.width() - 48)
        self.text.setMinimumHeight(max(0, self.text.heightForWidth(w)))

    def add_action(self, widget: QWidget):
        # The row is: stretch, buttons…, stretch. New buttons go just before the last stretch.
        if self.actions.count() < 2:
            self.actions.addStretch(1)
        self.actions.insertWidget(self.actions.count() - 1, widget)

    def clear_actions(self):
        while self.actions.count():
            item = self.actions.takeAt(0)
            if item.widget():
                item.widget().setParent(None)
        self.actions.addStretch(1)


class Banner(QFrame):
    """A slim message bar with an optional action link (e.g. 'Show all')."""
    action_clicked = Signal()

    def __init__(self, kind: str = "info", parent=None):
        super().__init__(parent)
        self.setProperty("role", {"info": "banner", "success": "bannerSuccess", "warning": "bannerWarning"}[kind])
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 8, 8, 8)
        row.setSpacing(8)
        self.icon = QLabel()
        icon_name = {"info": "info", "success": "check", "warning": "warning"}[kind]
        self.icon.setPixmap(icons.pixmap(icon_name, theme.current().text_muted, 16))
        self.text = label("", None, wrap=True)
        self.action = button("", "link")
        self.action.clicked.connect(self.action_clicked)
        row.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(self.text, 1)
        row.addWidget(self.action)
        self.hide()

    def show_message(self, text: str, action: str = ""):
        self.text.setText(text)
        self.action.setText(action)
        self.action.setVisible(bool(action))
        self.show()


class Collapsible(QWidget):
    """A section that opens and closes (progressive disclosure)."""

    def __init__(self, title: str, content: QWidget, expanded: bool = False, parent=None):
        super().__init__(parent)
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(6)
        self.toggle = QToolButton()
        self.toggle.setProperty("variant", "ghost")
        self.toggle.setText(title)
        self.toggle.setCheckable(True)
        self.toggle.setChecked(expanded)
        self.toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle.setStyleSheet("QToolButton { font-weight: 600; padding-left: 4px; }")
        self.content = content
        col.addWidget(self.toggle, 0, Qt.AlignmentFlag.AlignLeft)
        col.addWidget(content)
        self.toggle.toggled.connect(self._set)
        self._set(expanded)

    def _set(self, on: bool):
        t = theme.current()
        self.toggle.setIcon(icons.icon("chevron_down" if on else "chevron_right", t.text_muted, 16))
        self.content.setVisible(on)


class Toast(QFrame):
    """
    A short message at the bottom of the window ("Profile saved"), with an
    optional action such as Undo. It never blocks what the user is doing.
    """

    def __init__(self, host: QWidget):
        super().__init__(host)
        self.host = host
        self.setProperty("role", "toast")
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 10, 10, 10)
        row.setSpacing(12)
        self.text = QLabel()
        self.text.setStyleSheet("font-weight: 500;")
        self.action = QPushButton()
        self.action.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn = QPushButton("✕")
        self.close_btn.setAccessibleName("Dismiss message")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        row.addWidget(self.text, 1)
        row.addWidget(self.action)
        row.addWidget(self.close_btn)
        self.close_btn.clicked.connect(self.dismiss)
        self.action.clicked.connect(self._run_action)
        self._callback: Callable | None = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)
        self.effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.effect)
        self.fade = QPropertyAnimation(self.effect, b"opacity", self)
        self.fade.setDuration(160)
        self.hide()

    def show_message(self, text: str, action_text: str = "", callback: Callable | None = None, ms: int = 5000):
        self.text.setText(text)
        self._callback = callback
        self.action.setText(action_text)
        self.action.setVisible(bool(action_text))
        self.adjustSize()
        width = min(max(self.sizeHint().width(), 320), self.host.width() - 48)
        self.resize(width, self.sizeHint().height())
        self.move((self.host.width() - width) // 2, self.host.height() - self.height() - 28)
        self.raise_()
        self.show()
        self.fade.stop()
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.fade.start()
        self._timer.start(ms + (3000 if action_text else 0))

    def _run_action(self):
        callback, self._callback = self._callback, None
        self.dismiss()
        if callback:
            callback()

    def dismiss(self):
        self._timer.stop()
        self.hide()


# ---------------------------------------------------------------- table cell drawing
class ProductCellDelegate(QStyledItemDelegate):
    """
    Draws the Product column: picture (if any), the name in bold, and a smaller
    second line (brand · category), plus a SAMPLE tag for practice data.
    Expects the model to return a dict for Qt.UserRole + 10:
        {"name", "subtitle", "sample": bool, "pixmap": QPixmap | None, "tags": [str]}
    """
    ROLE = Qt.ItemDataRole.UserRole + 10

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex):
        data = index.data(self.ROLE)
        if not data:
            return super().paint(painter, option, index)
        t = theme.current()
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        opt.icon = type(opt.icon)()
        style = opt.widget.style() if opt.widget else None
        if style:
            style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setClipRect(option.rect)
        r = option.rect.adjusted(10, 6, -8, -6)
        x = r.left()
        pix = data.get("pixmap")
        if pix is not None:
            size = min(36, r.height())
            target = QRect(x, r.top() + (r.height() - size) // 2, size, size)
            path = QPainterPath()
            path.addRoundedRect(QRectF(target), 6, 6)
            painter.setClipPath(path)
            painter.drawPixmap(target, pix)
            painter.setClipping(False)
            x += size + 10
        base = QFont(option.font)
        bold = QFont(base)
        bold.setWeight(QFont.Weight.DemiBold)
        small = QFont(base)
        small.setPointSizeF(base.pointSizeF() * 0.9)
        fm_b, fm_s = QFontMetrics(bold), QFontMetrics(small)
        tags = list(data.get("tags", []))
        tag_w = sum(fm_s.horizontalAdvance(tg) + 22 for tg in tags)
        if r.right() - x - tag_w < 120:      # not enough room: the name matters more than the tag
            tags, tag_w = [], 0
        line1_y = r.top() + (r.height() - fm_b.height() - fm_s.height() - 2) // 2
        name = fm_b.elidedText(data["name"], Qt.TextElideMode.ElideRight, max(40, r.right() - x - tag_w))
        painter.setFont(bold)
        painter.setPen(QColor(t.text))
        painter.drawText(QRect(x, line1_y, r.right() - x, fm_b.height()), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
        # tags after the name
        tx = x + fm_b.horizontalAdvance(name) + 8
        painter.setFont(small)
        for tg in tags:
            w = fm_s.horizontalAdvance(tg) + 14
            rect = QRectF(tx, line1_y + (fm_b.height() - fm_s.height() - 4) / 2, w, fm_s.height() + 4)
            bg, fg = (t.warning_soft, t.warning) if tg == "SAMPLE" else (t.surface_alt, t.text_muted)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(bg))
            painter.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
            painter.setPen(QColor(fg))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, tg)
            tx += w + 6
        sub = fm_s.elidedText(data.get("subtitle", ""), Qt.TextElideMode.ElideRight, r.right() - x)
        painter.setPen(QColor(t.text_subtle))
        painter.drawText(QRect(x, line1_y + fm_b.height() + 2, r.right() - x, fm_s.height()),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, sub)
        painter.restore()

    def sizeHint(self, option, index):
        return QSize(260, 56)


class ScorePillDelegate(QStyledItemDelegate):
    """Draws the deal score as a colored pill with the number and the word (never color alone)."""
    ROLE = Qt.ItemDataRole.UserRole + 11       # (score:int, rating:str)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex):
        value = index.data(self.ROLE)
        if not value:
            return super().paint(painter, option, index)
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        style = opt.widget.style() if opt.widget else None
        if style:
            style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        score, rating = value
        bg, fg = theme.score_colors(score)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont(option.font)
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        fm = QFontMetrics(font)
        text = f"{score}  {rating}"
        w = fm.horizontalAdvance(text) + 20
        h = fm.height() + 8
        r = option.rect
        rect = QRectF(r.left() + 8, r.top() + (r.height() - h) / 2, w, h)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg)
        painter.drawRoundedRect(rect, h / 2, h / 2)
        painter.setPen(fg)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    def sizeHint(self, option, index):
        return QSize(140, 56)


def score_badge(score: int, rating: str, large: bool = False) -> QLabel:
    bg, fg = theme.score_colors(score)
    lab = QLabel(f"{score}  {rating}" if not large else f"{score}<span style='font-size:10pt'> /100 · {rating}</span>")
    size = "15pt" if large else "9.5pt"
    pad = "6px 14px" if large else "3px 10px"
    lab.setStyleSheet(f"background:{bg.name()}; color:{fg.name()}; border-radius:{14 if large else 11}px;"
                      f" padding:{pad}; font-weight:700; font-size:{size};")
    lab.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum)
    return lab


def meter(value: float | None, parent=None) -> QWidget:
    """A thin bar from 0 to 100% (for the score breakdown)."""
    from PySide6.QtWidgets import QProgressBar
    bar = QProgressBar(parent)
    bar.setRange(0, 100)
    bar.setTextVisible(False)
    bar.setValue(0 if value is None else int(round(value * 100)))
    bar.setEnabled(value is not None)
    bar.setFixedWidth(90)
    return bar


__all__ = [n for n in dir() if not n.startswith("_")]
_unused = (QPoint,)

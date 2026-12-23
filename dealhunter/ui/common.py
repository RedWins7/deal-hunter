"""Small helpers shared by all screens: colors, number formatting, a change signal."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDoubleSpinBox, QLabel, QWidget

SAMPLE_COLOR = QColor("#B45309")      # dark orange text for SAMPLE rows
SAMPLE_BG = QColor("#FFF7ED")


class DataBus(QObject):
    """Every screen listens to this; emitting it tells all of them to refresh."""
    changed = Signal()


def score_colors(score: int) -> tuple[QColor, QColor]:
    """(background, text) for a score badge."""
    if score >= 90:
        return QColor("#15803D"), QColor("white")     # exceptional: strong green
    if score >= 75:
        return QColor("#4ADE80"), QColor("#052E16")   # great: green
    if score >= 60:
        return QColor("#FDE047"), QColor("#422006")   # good: yellow
    if score >= 40:
        return QColor("#FED7AA"), QColor("#431407")   # fair: light orange
    return QColor("#E5E7EB"), QColor("#374151")       # weak: gray


def money(value: float | None, currency: str = "$") -> str:
    return "—" if value is None else f"{currency}{value:,.2f}"


def pct(value: float | None) -> str:
    return "—" if value is None else f"{value:.0f}%"


def local_time(dt: datetime | None) -> str:
    if dt is None:
        return "—"
    return dt.astimezone().strftime("%Y-%m-%d %H:%M")


def split_list(text: str) -> list[str]:
    """'cat food, Friskies ,, Purina' -> ['cat food', 'Friskies', 'Purina']"""
    return [part.strip() for part in text.split(",") if part.strip()]


def join_list(values: list[str]) -> str:
    return ", ".join(values)


def money_spin(maximum: float = 1_000_000, no_limit_text: str | None = "No limit",
               currency: str = "$") -> QDoubleSpinBox:
    """A number box for prices. If no_limit_text is given, 0 means 'no limit'."""
    box = QDoubleSpinBox()
    box.setDecimals(2)
    box.setRange(0, maximum)
    box.setPrefix(currency)
    box.setSingleStep(1.0)
    if no_limit_text:
        box.setSpecialValueText(no_limit_text)
    return box


def spin_value_or_none(box: QDoubleSpinBox) -> float | None:
    return None if box.value() == box.minimum() and box.specialValueText() else box.value()


def hint(text: str) -> QLabel:
    """A small gray explanation line."""
    label = QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet("color: #6B7280; font-size: 11px;")
    return label


def set_spin_optional(box: QDoubleSpinBox, value: float | None) -> None:
    box.setValue(box.minimum() if value is None else value)


def fit_to_screen(widget: QWidget, width: int, height: int) -> None:
    """Resize a window, but never larger than the screen (small laptops are 1366x768)."""
    from PySide6.QtGui import QGuiApplication
    screen = QGuiApplication.primaryScreen()
    if screen is not None:
        area = screen.availableGeometry()
        width = min(width, area.width() - 40)
        height = min(height, area.height() - 60)
    widget.resize(width, height)


def clear_layout(widget: QWidget) -> None:
    layout = widget.layout()
    while layout is not None and layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()

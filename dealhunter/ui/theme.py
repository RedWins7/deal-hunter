"""
Deal Hunter's design system: one place for colors, type, spacing and the
stylesheet that applies them to every screen.

Principles (from HCI research and platform guidelines):
- Contrast: body text meets WCAG 2.2 AA (4.5:1) in both themes; large/secondary text >= 3:1.
- One accent color (green = savings) used for primary actions and selection only.
- 4/8 px spacing grid; 8 px corner radius; targets at least 32 px tall (Fitts's law).
- Color is never the only signal: scores always show a number and a word.
- Follows the Windows light/dark setting by default; can be overridden in Settings.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor, QFont, QGuiApplication, QPalette
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class Theme:
    name: str
    bg: str             # window background
    surface: str        # cards, tables, inputs
    surface_alt: str    # hover, subtle fills, sidebar
    border: str
    border_strong: str
    text: str
    text_muted: str     # secondary text (>= 4.5:1 on surface)
    text_subtle: str    # hints and captions (>= 4.5:1 on surface)
    primary: str        # accent background (buttons, toggles)
    primary_hover: str
    on_primary: str     # text on the accent
    primary_soft: str   # selected rows, active nav item
    primary_text: str   # accent used as text (links, active labels)
    danger: str
    danger_soft: str
    warning: str
    warning_soft: str
    info_soft: str
    focus: str


LIGHT = Theme(
    name="light",
    bg="#F5F6F8", surface="#FFFFFF", surface_alt="#EEF0F3",
    border="#E1E4E9", border_strong="#C5CBD3",
    text="#111827", text_muted="#374151", text_subtle="#5B6472",
    primary="#15803D", primary_hover="#166534", on_primary="#FFFFFF",
    primary_soft="#E3F6E9", primary_text="#136B32",
    danger="#B91C1C", danger_soft="#FDECEC",
    warning="#92400E", warning_soft="#FEF3C7",
    info_soft="#EAF1FE", focus="#2563EB",
)

DARK = Theme(
    name="dark",
    bg="#0E1014", surface="#161A20", surface_alt="#1E232B",
    border="#2A3038", border_strong="#3B434E",
    text="#F2F4F7", text_muted="#D0D5DD", text_subtle="#A3ABB8",
    primary="#3FBF6A", primary_hover="#5ACD80", on_primary="#06210F",
    primary_soft="#16301F", primary_text="#6EDB92",
    danger="#F87171", danger_soft="#3A1717",
    warning="#FBBF24", warning_soft="#3A2A0B",
    info_soft="#172235", focus="#60A5FA",
)

# Score badges: (background, text). Each pair is >= 4.5:1 and works on both themes.
SCORE_COLORS = [
    (90, "#15803D", "#FFFFFF"),   # Exceptional
    (75, "#BBF7D0", "#064E23"),   # Great
    (60, "#FEF08A", "#713F12"),   # Good
    (40, "#FED7AA", "#7C2D12"),   # Fair
    (0,  "#E5E7EB", "#374151"),   # Weak
]

FONT_FAMILIES = ["Segoe UI Variable Text", "Segoe UI", "Inter", "Noto Sans", "Helvetica Neue", "Arial"]
BASE_PT = 10.5        # body text size: 10.5 pt = 14 px, the Windows (Fluent) body size

_current: Theme = LIGHT


def current() -> Theme:
    return _current


def score_colors(score: int) -> tuple[QColor, QColor]:
    for threshold, bg, fg in SCORE_COLORS:
        if score >= threshold:
            return QColor(bg), QColor(fg)
    return QColor(SCORE_COLORS[-1][1]), QColor(SCORE_COLORS[-1][2])


def system_prefers_dark() -> bool:
    try:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except AttributeError:
        return False


def resolve(mode: str) -> Theme:
    """mode: 'system', 'light' or 'dark'."""
    if mode == "dark":
        return DARK
    if mode == "light":
        return LIGHT
    return DARK if system_prefers_dark() else LIGHT


def app_font() -> QFont:
    font = QFont()
    font.setFamilies(FONT_FAMILIES)
    font.setPointSizeF(BASE_PT)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


def apply(app: QApplication, mode: str = "system") -> Theme:
    """Apply a theme to the whole app. Safe to call again to switch themes."""
    global _current
    t = resolve(mode)
    _current = t
    app.setStyle("Fusion")
    app.setFont(app_font())

    pal = QPalette()
    roles = {
        QPalette.ColorRole.Window: t.bg, QPalette.ColorRole.Base: t.surface,
        QPalette.ColorRole.AlternateBase: t.surface_alt, QPalette.ColorRole.Text: t.text,
        QPalette.ColorRole.WindowText: t.text, QPalette.ColorRole.Button: t.surface,
        QPalette.ColorRole.ButtonText: t.text, QPalette.ColorRole.Highlight: t.primary_soft,
        QPalette.ColorRole.HighlightedText: t.text, QPalette.ColorRole.ToolTipBase: t.text,
        QPalette.ColorRole.ToolTipText: t.surface, QPalette.ColorRole.PlaceholderText: t.text_subtle,
        QPalette.ColorRole.Link: t.primary_text, QPalette.ColorRole.Mid: t.border,
        QPalette.ColorRole.Midlight: t.border, QPalette.ColorRole.Dark: t.border_strong,
        QPalette.ColorRole.Light: t.surface, QPalette.ColorRole.Shadow: t.border_strong,
    }
    for role, color in roles.items():
        pal.setColor(role, QColor(color))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor(t.text_subtle))
    app.setPalette(pal)
    from .. import paths
    from .icons import write_svg
    folder = paths.DATA_DIR / "ui"
    try:
        files = {"check": write_svg("check", t.on_primary, folder).as_posix(),
                 "down": write_svg("chevron_down", t.text_muted, folder, 2.2).as_posix(),
                 "up": write_svg("chevron_up", t.text_muted, folder, 2.2).as_posix()}
    except OSError:
        files = {"check": "", "down": "", "up": ""}
    app.setStyleSheet(stylesheet(t, files))
    return t


def stylesheet(t: Theme, files: dict | None = None) -> str:
    files = files or {"check": "", "down": "", "up": ""}
    check_icon, down, up = files["check"], files["down"], files["up"]
    return f"""
* {{ outline: none; }}
QWidget {{ color: {t.text}; }}
QMainWindow, QDialog {{ background: {t.bg}; }}
QToolTip {{ background: {t.text}; color: {t.surface}; border: none; padding: 6px 8px; border-radius: 6px; }}

/* ---------- Typography helpers (set with setProperty("role", ...)) ---------- */
QLabel[role="title"] {{ font-size: 20pt; font-weight: 600; }}
QLabel[role="subtitle"] {{ color: {t.text_subtle}; font-size: 10.5pt; }}
QLabel[role="section"] {{ font-size: 12pt; font-weight: 600; }}
QLabel[role="caption"] {{ color: {t.text_subtle}; font-size: 9.5pt; }}
QLabel[role="muted"] {{ color: {t.text_muted}; }}
QLabel[role="error"] {{ color: {t.danger}; font-size: 9.5pt; }}
QLabel[role="statValue"] {{ font-size: 20pt; font-weight: 700; }}
QLabel[role="statLabel"] {{ color: {t.text_subtle}; font-size: 9.5pt; font-weight: 600; }}
QLabel[role="pill"] {{ background: {t.surface_alt}; color: {t.text_muted}; border-radius: 6px;
    padding: 3px 8px; font-size: 9.5pt; font-weight: 600; }}
QLabel[role="pillAccent"] {{ background: {t.primary_soft}; color: {t.primary_text}; border-radius: 6px;
    padding: 3px 8px; font-size: 9.5pt; font-weight: 600; }}
QLabel[role="pillWarning"] {{ background: {t.warning_soft}; color: {t.warning}; border-radius: 6px;
    padding: 3px 8px; font-size: 9.5pt; font-weight: 600; }}

/* ---------- Cards and panels ---------- */
QFrame[role="card"] {{ background: {t.surface}; border: 1px solid {t.border}; border-radius: 10px; }}
QFrame[role="card"]:hover[clickable="true"] {{ border-color: {t.border_strong}; }}
QFrame[role="banner"] {{ background: {t.info_soft}; border: 1px solid {t.border}; border-radius: 8px; }}
QFrame[role="bannerSuccess"] {{ background: {t.primary_soft}; border: 1px solid {t.primary}; border-radius: 8px; }}
QFrame[role="bannerWarning"] {{ background: {t.warning_soft}; border: 1px solid {t.border}; border-radius: 8px; }}
QFrame[role="divider"] {{ background: {t.border}; max-height: 1px; min-height: 1px; border: none; }}
QFrame[role="toast"] {{ background: {t.text}; border-radius: 10px; }}
QFrame[role="toast"] QLabel {{ color: {t.surface}; }}
QFrame[role="toast"] QPushButton {{ background: transparent; color: {t.primary_soft}; border: none;
    font-weight: 700; padding: 4px 8px; min-height: 0; }}

/* ---------- Sidebar navigation ---------- */
QFrame#Sidebar {{ background: {t.surface}; border: none; border-right: 1px solid {t.border}; }}
QLabel#AppName {{ font-size: 14pt; font-weight: 700; }}
QListWidget#Nav {{ background: transparent; border: none; padding: 4px 0; }}
QListWidget#Nav::item {{ padding-left: 10px; margin: 2px 10px; border-radius: 8px; color: {t.text_muted}; }}
QListWidget#Nav::item:hover {{ background: {t.surface_alt}; color: {t.text}; }}
QListWidget#Nav::item:selected {{ background: {t.primary_soft}; color: {t.primary_text}; font-weight: 600; }}

/* ---------- Buttons ---------- */
QPushButton, QToolButton {{ background: {t.surface}; color: {t.text}; border: 1px solid {t.border_strong};
    border-radius: 8px; padding: 6px 14px; min-height: 22px; font-weight: 500; }}
QPushButton:hover, QToolButton:hover {{ background: {t.surface_alt}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {t.border}; }}
QPushButton:focus, QToolButton:focus {{ border: 2px solid {t.focus}; padding: 5px 13px; }}
QPushButton:disabled, QToolButton:disabled {{ color: {t.text_subtle}; background: {t.surface_alt}; border-color: {t.border}; }}
QPushButton[variant="primary"] {{ background: {t.primary}; color: {t.on_primary}; border: 1px solid {t.primary}; font-weight: 600; }}
QPushButton[variant="primary"]:hover {{ background: {t.primary_hover}; border-color: {t.primary_hover}; }}
QPushButton[variant="primary"]:disabled {{ background: {t.border}; color: {t.text_subtle}; border-color: {t.border}; }}
QPushButton[variant="danger"] {{ color: {t.danger}; }}
QPushButton[variant="danger"]:hover {{ background: {t.danger_soft}; }}
QPushButton[variant="ghost"], QToolButton[variant="ghost"] {{ background: transparent; border: 1px solid transparent; color: {t.text_muted}; }}
QPushButton[variant="ghost"]:hover, QToolButton[variant="ghost"]:hover {{ background: {t.surface_alt}; color: {t.text}; }}
QPushButton[variant="link"] {{ background: transparent; border: none; color: {t.primary_text}; padding: 2px 4px;
    font-weight: 600; min-height: 0; }}
QPushButton[variant="link"]:hover {{ text-decoration: underline; }}
QPushButton[variant="chip"] {{ border-radius: 16px; padding: 5px 12px; color: {t.text_muted}; }}
QPushButton[variant="chip"]:checked {{ background: {t.primary_soft}; border-color: {t.primary}; color: {t.primary_text}; font-weight: 600; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}
QToolButton[iconOnly="true"] {{ padding: 0; }}

/* ---------- Inputs ---------- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateTimeEdit, QPlainTextEdit, QTextEdit {{
    background: {t.surface}; color: {t.text}; border: 1px solid {t.border_strong}; border-radius: 8px;
    padding: 5px 9px; min-height: 22px; selection-background-color: {t.primary}; selection-color: {t.on_primary}; }}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QDateTimeEdit:hover, QPlainTextEdit:hover {{ border-color: {t.text_subtle}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateTimeEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {{
    border: 2px solid {t.focus}; padding: 4px 8px; }}
QLineEdit[invalid="true"], QComboBox[invalid="true"], QDoubleSpinBox[invalid="true"] {{ border: 2px solid {t.danger}; padding: 4px 8px; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{ background: {t.surface_alt}; color: {t.text_subtle}; }}
QComboBox::drop-down {{ border: none; width: 26px; subcontrol-origin: padding; subcontrol-position: center right; }}
QComboBox::down-arrow {{ image: url("{down}"); width: 14px; height: 14px; margin-right: 8px; }}
QComboBox:editable {{ padding-right: 26px; }}
QComboBox QAbstractItemView {{ background: {t.surface}; border: 1px solid {t.border_strong}; border-radius: 8px;
    padding: 4px; selection-background-color: {t.primary_soft}; selection-color: {t.text}; outline: none; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button,
QDateTimeEdit::up-button, QDateTimeEdit::down-button {{ width: 20px; border: none; background: transparent; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow, QDateTimeEdit::up-arrow {{ image: url("{up}"); width: 11px; height: 11px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow, QDateTimeEdit::down-arrow {{ image: url("{down}"); width: 11px; height: 11px; }}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{ background: {t.surface_alt}; border-radius: 4px; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid {t.border_strong}; background: {t.surface}; }}
QCheckBox::indicator:hover {{ border-color: {t.primary}; }}
QCheckBox::indicator:checked {{ background: {t.primary}; border-color: {t.primary}; image: url("{check_icon}"); }}
QCheckBox:focus {{ color: {t.text}; }}

/* ---------- Tables ---------- */
QTableView, QTableWidget, QListWidget {{ background: {t.surface}; border: 1px solid {t.border}; border-radius: 10px;
    gridline-color: transparent; selection-background-color: {t.primary_soft}; selection-color: {t.text}; }}
QTableView::item, QTableWidget::item {{ border-bottom: 1px solid {t.border}; padding: 0 8px; }}
QTableView::item:hover, QTableWidget::item:hover {{ background: {t.surface_alt}; }}
QTableView::item:selected, QTableWidget::item:selected {{ background: {t.primary_soft}; color: {t.text}; }}
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section {{ background: {t.surface}; color: {t.text_subtle}; border: none; border-bottom: 1px solid {t.border};
    padding: 8px 8px; font-size: 9.5pt; font-weight: 600; }}
QHeaderView::section:hover {{ color: {t.text}; }}
QTableCornerButton::section {{ background: {t.surface}; border: none; }}

/* ---------- Scroll bars ---------- */
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle {{ background: {t.border_strong}; border-radius: 4px; min-height: 32px; min-width: 32px; }}
QScrollBar::handle:hover {{ background: {t.text_subtle}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; border: none; width: 0; height: 0; }}

/* ---------- Menus, splitters, text browser ---------- */
QMenu {{ background: {t.surface}; border: 1px solid {t.border_strong}; border-radius: 8px; padding: 4px; }}
QMenu::item {{ padding: 7px 24px 7px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background: {t.surface_alt}; }}
QMenu::separator {{ height: 1px; background: {t.border}; margin: 4px 8px; }}
QSplitter::handle {{ background: transparent; }}
QSplitter::handle:horizontal {{ width: 12px; }}
QSplitter::handle:vertical {{ height: 12px; }}
QTextBrowser {{ background: transparent; border: none; }}
QProgressBar {{ background: {t.surface_alt}; border: none; border-radius: 4px; max-height: 8px; min-height: 8px; }}
QProgressBar::chunk {{ background: {t.primary}; border-radius: 4px; }}
QMessageBox QLabel {{ min-width: 280px; }}
QStatusBar {{ background: {t.surface}; border-top: 1px solid {t.border}; color: {t.text_subtle}; }}
"""

r"""
Deal Hunter - starting point of the application.

Normal use: install with DealHunter-Setup.exe, then use the Deal Hunter shortcut.
From the source folder: double-click "Start Deal Hunter.bat".
"""

import logging
import sys
import traceback

from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from dealhunter import APP_NAME, paths
from dealhunter.services.app_context import AppContext
from dealhunter.ui import theme
from dealhunter.ui.main_window import MainWindow


def follow_windows_theme(app, ctx, window) -> None:
    """When the theme is "Match Windows", switch light/dark as soon as Windows does."""
    def changed(*_):
        if (ctx.settings.get("theme") or "system") == "system":
            before = theme.current().name
            theme.apply(app, "system")
            if theme.current().name != before:
                window.rebuild_for_theme()
    try:
        app.styleHints().colorSchemeChanged.connect(changed)
    except AttributeError:
        pass


def setup_logging() -> None:
    """Write problems to data/logs/deal_hunter.log so they can be diagnosed later."""
    paths.ensure_dirs()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(paths.LOG_DIR / "deal_hunter.log", encoding="utf-8")],
    )


def show_unexpected_error(exc_type, exc, tb) -> None:
    """Instead of silently crashing, log the error and show it to the user."""
    details = "".join(traceback.format_exception(exc_type, exc, tb))
    logging.getLogger("deal_hunter").error("Unexpected error:\n%s", details)
    if QApplication.instance():
        box = QMessageBox(QMessageBox.Icon.Critical, "Deal Hunter: unexpected error",
                          "Something went wrong. Your data is safe.\n\n"
                          f"The details were saved to:\n{paths.LOG_DIR / 'deal_hunter.log'}\n\n"
                          "Please send the details below to your developer.")
        box.setDetailedText(details)
        box.exec()


def main() -> int:
    setup_logging()
    sys.excepthook = show_unexpected_error
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    icon = Path(__file__).resolve().parent / "dealhunter" / "ui" / "icon.png"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    ctx = AppContext()
    mode = ctx.settings.get("theme") or "system"
    theme.apply(app, mode)
    window = MainWindow(ctx)
    follow_windows_theme(app, ctx, window)
    window.show()
    window.first_run()
    window.updates.start()
    logging.getLogger("deal_hunter").info("Deal Hunter started")
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

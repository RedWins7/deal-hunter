"""
The "Search for deals" button's machinery, and the "Open in browser" window.

The search itself runs in a background thread (network only), so the window
stays responsive; results are saved on the main thread when it finishes.
"""

from __future__ import annotations

from datetime import datetime, timezone

from PySide6.QtCore import QObject, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QHBoxLayout, QLineEdit, QProgressBar,
                               QVBoxLayout, QWidget)

from ..services import searcher, store_links
from .widgets import Card, FlowLayout, button, label


class _Worker(QObject):
    progress = Signal(int, int, str)
    finished = Signal(list)

    def __init__(self, connectors, queries, profiles):
        super().__init__()
        self.connectors, self.queries, self.profiles = connectors, queries, profiles
        self.cancel = False

    def run(self):
        results = searcher.run_searches(self.connectors, self.queries,
                                        progress=lambda d, t, s: self.progress.emit(d, t, s),
                                        cancelled=lambda: self.cancel, profiles=self.profiles)
        self.finished.emit(results)


class SearchRunner(QObject):
    """Starts a search, reports progress, and saves the results when it's done."""
    started = Signal()
    progress = Signal(int, int, str)
    done = Signal(object)          # SearchReport, or None if there was nothing to search

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self._thread: QThread | None = None
        self._worker: _Worker | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None

    def sources(self):
        off = set(self.ctx.settings.get("disabled_sources") or [])
        return [c for c in self.ctx.connectors if c.searches and c.id not in off]

    def start(self) -> str | None:
        """Start searching. Returns a reason if it can't start."""
        if self.running:
            return None
        queries = searcher.query_groups(self.ctx.profiles.list())
        if not queries:
            return "no_profiles"
        sources = self.sources()
        if not sources:
            return "no_sources"
        self._thread = QThread(self)
        self._worker = _Worker(sources, queries, self.ctx.profiles.list())
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self.progress)
        self._worker.finished.connect(self._finished)
        self._thread.start()
        self.started.emit()
        return None

    def cancel(self):
        if self._worker is not None:
            self._worker.cancel = True

    def _finished(self, results):
        cancelled = bool(self._worker and self._worker.cancel)
        self._thread.quit()
        self._thread.wait()
        self._thread.deleteLater()
        self._worker.deleteLater()
        self._thread = self._worker = None
        report = searcher.save_results(self.ctx, results)
        report.cancelled = cancelled
        self.ctx.settings.set("last_search", datetime.now(timezone.utc).replace(microsecond=0).isoformat())
        self.done.emit(report)

    def shutdown(self):
        """On closing the app: stop the search and wait briefly for it."""
        if self._thread is not None:
            self.cancel()
            self._thread.quit()
            self._thread.wait(3000)


class SearchProgress(Card):
    """Shown on the Deals page while a search runs."""

    def __init__(self, on_cancel, parent=None):
        super().__init__(parent)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.text = label("Searching for deals…", "section")
        self.detail = label("", "caption")
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        texts.addWidget(self.text)
        texts.addWidget(self.detail)
        texts.addWidget(self.bar)
        row.addLayout(texts, 1)
        row.addWidget(button("Cancel", slot=on_cancel))
        self.body.addLayout(row)

    def set_progress(self, done: int, total: int, what: str):
        self.bar.setRange(0, max(1, total))
        self.bar.setValue(done)
        if not what:
            self.detail.setText("Saving what was found…")
        elif "checking deal" in what:
            self.detail.setText(what.replace(": checking", ": making sure each deal is still on. Checking"))
        else:
            self.detail.setText(f"Searching {what}")


class BrowserDialog(QDialog):
    """Open stores the app can't search, in your own browser, already searched for your words."""

    def __init__(self, ctx, parent=None, profile_id: int | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setWindowTitle("Open stores in your browser")
        col = QVBoxLayout(self)
        col.setContentsMargins(24, 22, 24, 20)
        col.setSpacing(14)
        col.addWidget(label("Search other stores", "title"))
        note = label("These stores don't allow apps to search them, so they open in your browser.", "subtitle",
                     wrap=True)
        note.setToolTip("Deal Hunter only opens the link. It doesn't read or collect anything from these pages.")
        col.addWidget(note)

        form = QFormLayout()
        form.setHorizontalSpacing(16)
        self.profile = QComboBox()
        profiles = [p for p in ctx.profiles.list() if p.keywords or p.name]
        for p in profiles:
            self.profile.addItem(p.name, p.id)
        self.words = QLineEdit()
        self.words.setPlaceholderText("What to search for")
        form.addRow("Profile", self.profile)
        form.addRow("Search for", self.words)
        col.addLayout(form)
        self._profiles = {p.id: p for p in profiles}
        self.profile.currentIndexChanged.connect(self._fill_words)
        if profile_id is not None and self.profile.findData(profile_id) >= 0:
            self.profile.setCurrentIndex(self.profile.findData(profile_id))
        self._fill_words()
        if not profiles:
            self.profile.setEnabled(False)

        host = QWidget()
        flow = FlowLayout(host, 8)
        stores = store_links.chosen(ctx.settings)
        for s in stores:
            flow.addWidget(button(s.name, None, "external", f"Open {s.name} search results",
                                  lambda _=False, s=s: self._open([s])))
        col.addWidget(host)
        if not stores:
            col.addWidget(label("No stores chosen. Pick some in Settings.", "caption"))

        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button("Close", slot=self.reject))
        open_all = button(f"Open all {len(stores)}", "primary", "external",
                          "Open every store in its own browser tab", lambda: self._open(stores))
        open_all.setEnabled(bool(stores))
        foot.addWidget(open_all)
        col.addLayout(foot)
        self.resize(560, self.sizeHint().height())

    def _fill_words(self):
        p = self._profiles.get(self.profile.currentData())
        if p:
            self.words.setText((p.keywords or [p.name])[0])

    def _open(self, stores):
        words = self.words.text().strip()
        if not words:
            self.words.setFocus()
            return
        for s in stores:
            QDesktopServices.openUrl(QUrl(s.url(words)))

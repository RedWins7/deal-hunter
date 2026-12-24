"""
Finds every retailer integration in this folder automatically.

To add a retailer later, you just add a new file here. Nothing else in the app
needs to change. A file that fails to load is reported, not fatal.
"""

from __future__ import annotations

import importlib
import logging
import pkgutil

from . import __path__ as _package_path
from .base import RetailerConnector

log = logging.getLogger(__name__)
_SKIP = {"base", "registry", "http"}


def discover() -> tuple[list[RetailerConnector], list[str]]:
    """Return (working connectors, error messages for files that failed to load)."""
    connectors: list[RetailerConnector] = []
    errors: list[str] = []
    for info in pkgutil.iter_modules(_package_path):
        if info.name in _SKIP or info.name.startswith("_"):
            continue
        try:
            module = importlib.import_module(f"{__package__}.{info.name}")
            cls = getattr(module, "CONNECTOR", None)
            if cls is None:
                continue
            connectors.append(cls())
        except Exception as exc:
            log.exception("Could not load retailer module %s", info.name)
            errors.append(f"{info.name}: {exc}")
    connectors.sort(key=lambda c: (c.id != "manual", c.name.lower()))
    return connectors, errors

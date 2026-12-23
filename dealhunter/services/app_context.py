"""
AppContext: one object that holds the database connection, the repositories
and the unit catalog, so every screen uses the same data.
"""

from __future__ import annotations

import sqlite3

from ..core.units import UnitCatalog
from ..data.database import connect
from ..data.repositories import ProductRepository, ProfileRepository, SettingsRepository
from ..retailers import registry
from . import deal_engine


class AppContext:
    def __init__(self, conn: sqlite3.Connection | None = None):
        self.conn = conn or connect()
        self.profiles = ProfileRepository(self.conn)
        self.products = ProductRepository(self.conn)
        self.settings = SettingsRepository(self.conn)
        self.connectors, self.connector_errors = registry.discover()
        self.catalog = UnitCatalog.default()
        self.reload_units()

    @property
    def currency(self) -> str:
        return self.settings.get("currency") or "$"

    def reload_units(self) -> list[str]:
        """Rebuild the unit catalog from Settings. Returns problems found (if any)."""
        catalog = UnitCatalog.default()
        catalog.display_units.update(self.settings.get("display_units") or {})
        problems = []
        for cu in self.settings.get("custom_units") or []:
            try:
                catalog.add_custom(cu["name"], per_unit=cu.get("per_unit") or None,
                                   factor=float(cu.get("factor") or 1))
            except (ValueError, KeyError) as exc:
                problems.append(str(exc))
        self.catalog = catalog
        return problems

    def evaluate_deals(self) -> list[deal_engine.Deal]:
        return deal_engine.evaluate(self.products.list(), self.products.all_observations(),
                                    self.profiles.list(), self.catalog, self.currency)

"""
Saving and loading. The rest of the app never writes SQL directly; it asks
these classes instead. That keeps database details in one place.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

from ..core.models import PriceObservation, Product, SearchProfile, now_utc


def _iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def _parse(text: str) -> datetime:
    dt = datetime.fromisoformat(text)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _stock_to_db(value: bool | None):
    return None if value is None else int(bool(value))


def _stock_from_db(value) -> bool | None:
    return None if value is None else bool(value)


class ProfileRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.on_change = lambda: None     # AppContext sets this to clear its cache

    def list(self) -> list[SearchProfile]:
        rows = self.conn.execute("SELECT * FROM profiles ORDER BY name COLLATE NOCASE").fetchall()
        return [self._from_row(r) for r in rows]

    def get(self, profile_id: int) -> SearchProfile | None:
        row = self.conn.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        return self._from_row(row) if row else None

    def save(self, profile: SearchProfile) -> SearchProfile:
        data = json.dumps(profile.to_dict())
        now = _iso(now_utc())
        with self.conn:
            if profile.id is None:
                cur = self.conn.execute(
                    "INSERT INTO profiles (name, active, data, created_at, updated_at) VALUES (?,?,?,?,?)",
                    (profile.name, int(profile.active), data, now, now))
                profile.id = cur.lastrowid
            else:
                self.conn.execute(
                    "UPDATE profiles SET name=?, active=?, data=?, updated_at=? WHERE id=?",
                    (profile.name, int(profile.active), data, now, profile.id))
        self.on_change()
        return profile

    def duplicate(self, profile_id: int) -> SearchProfile | None:
        original = self.get(profile_id)
        if original is None:
            return None
        names = {p.name for p in self.list()}
        new_name, n = f"{original.name} (copy)", 2
        while new_name in names:
            new_name, n = f"{original.name} (copy {n})", n + 1
        copy = SearchProfile.from_dict(original.to_dict())
        copy.name = new_name
        return self.save(copy)

    def delete(self, profile_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
        self.on_change()

    def set_active(self, profile_id: int, active: bool) -> None:
        profile = self.get(profile_id)
        if profile:
            profile.active = active
            self.save(profile)

    @staticmethod
    def _from_row(row) -> SearchProfile:
        data = json.loads(row["data"])
        data["name"] = row["name"]
        data["active"] = bool(row["active"])
        return SearchProfile.from_dict(data, profile_id=row["id"])


class ProductRepository:
    COLUMNS = ["name", "brand", "category", "retailer", "url", "image", "condition",
               "quantity_amount", "quantity_unit", "quantity_text", "source",
               "retailer_product_id", "notes"]

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.on_change = lambda: None     # AppContext sets this to clear its cache

    # ---------- products ----------
    def list(self) -> list[Product]:
        rows = self.conn.execute("SELECT * FROM products ORDER BY name COLLATE NOCASE").fetchall()
        return [self._product(r) for r in rows]

    def get(self, product_id: int) -> Product | None:
        row = self.conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        return self._product(row) if row else None

    def save(self, product: Product) -> Product:
        values = [getattr(product, c) for c in self.COLUMNS]
        with self.conn:
            if product.id is None:
                cols = ", ".join(self.COLUMNS + ["created_at"])
                marks = ", ".join("?" * (len(self.COLUMNS) + 1))
                cur = self.conn.execute(f"INSERT INTO products ({cols}) VALUES ({marks})",
                                        values + [_iso(product.created_at)])
                product.id = cur.lastrowid
            else:
                sets = ", ".join(f"{c} = ?" for c in self.COLUMNS)
                self.conn.execute(f"UPDATE products SET {sets} WHERE id = ?", values + [product.id])
        self.on_change()
        return product

    def find_external(self, source: str, retailer_product_id: str) -> Product | None:
        """The product a store connection saved before, if any (so a search updates it, not duplicates it)."""
        row = self.conn.execute(
            "SELECT * FROM products WHERE source = ? AND retailer_product_id = ? LIMIT 1",
            (source, retailer_product_id)).fetchone()
        return self._product(row) if row else None

    def delete(self, product_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
        self.on_change()

    def delete_by_source(self, source: str) -> int:
        with self.conn:
            cur = self.conn.execute("DELETE FROM products WHERE source = ?", (source,))
        self.on_change()
        return cur.rowcount

    def count_by_source(self, source: str) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM products WHERE source = ?", (source,)).fetchone()[0]

    def distinct_values(self, column: str) -> list[str]:
        if column not in ("category", "retailer", "brand"):
            raise ValueError(column)
        rows = self.conn.execute(
            f"SELECT DISTINCT {column} FROM products WHERE {column} != '' ORDER BY {column} COLLATE NOCASE")
        return [r[0] for r in rows]

    # ---------- price observations ----------
    def add_observation(self, obs: PriceObservation) -> PriceObservation:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO price_observations (product_id, observed_at, price, reference_price, "
                "shipping, coupon, in_stock, source) VALUES (?,?,?,?,?,?,?,?)",
                (obs.product_id, _iso(obs.observed_at), obs.price, obs.reference_price,
                 obs.shipping, obs.coupon, _stock_to_db(obs.in_stock), obs.source))
            obs.id = cur.lastrowid
        self.on_change()
        return obs

    def observations(self, product_id: int) -> list[PriceObservation]:
        rows = self.conn.execute(
            "SELECT * FROM price_observations WHERE product_id = ? ORDER BY observed_at, id",
            (product_id,)).fetchall()
        return [self._obs(r) for r in rows]

    def all_observations(self) -> dict[int, list[PriceObservation]]:
        result: dict[int, list[PriceObservation]] = {}
        for r in self.conn.execute("SELECT * FROM price_observations ORDER BY observed_at, id"):
            result.setdefault(r["product_id"], []).append(self._obs(r))
        return result

    def delete_observation(self, obs_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM price_observations WHERE id = ?", (obs_id,))
        self.on_change()

    @staticmethod
    def _product(r) -> Product:
        return Product(
            id=r["id"], name=r["name"], brand=r["brand"], category=r["category"],
            retailer=r["retailer"], url=r["url"], image=r["image"], condition=r["condition"],
            quantity_amount=r["quantity_amount"], quantity_unit=r["quantity_unit"],
            quantity_text=r["quantity_text"], source=r["source"],
            retailer_product_id=r["retailer_product_id"], notes=r["notes"],
            created_at=_parse(r["created_at"]))

    @staticmethod
    def _obs(r) -> PriceObservation:
        return PriceObservation(
            id=r["id"], product_id=r["product_id"], observed_at=_parse(r["observed_at"]),
            price=r["price"], reference_price=r["reference_price"], shipping=r["shipping"],
            coupon=r["coupon"], in_stock=_stock_from_db(r["in_stock"]), source=r["source"])


class SettingsRepository:
    DEFAULTS = {
        "currency": "$",
        "display_units": {"mass": "lb", "volume": "fl oz", "data": "TB"},
        "custom_units": [],          # list of {"name", "per_unit", "factor"}
        "notify_min_score": 85,
        "inventory_enabled": False,
        "first_run_done": False,
        "auto_update": True,
        "last_update_check": "",
        "theme": "system",           # "system", "light" or "dark"
        "ui_state": {},              # window size, column choices, filters
        "last_seen_version": "",
        "browser_stores": None,      # None = the default list in store_links
        "disabled_sources": [],
        "last_search": "",
    }

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.on_change = lambda: None     # AppContext sets this to clear its cache

    def get(self, key: str):
        row = self.conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        if row is None:
            default = self.DEFAULTS.get(key)
            return json.loads(json.dumps(default))   # a fresh copy
        return json.loads(row["value"])

    def set(self, key: str, value) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, json.dumps(value)))
        self.on_change()

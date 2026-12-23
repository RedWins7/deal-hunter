"""
The database: one SQLite file (data/deal_hunter.db) on your computer.

The database has a version number. When a future phase needs new tables or
columns, we add a new step to MIGRATIONS; your existing data is upgraded
automatically and never thrown away.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from .. import paths

MIGRATIONS: list[str] = [
    # Version 1 - Phase 1
    """
    CREATE TABLE profiles (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        name        TEXT NOT NULL,
        active      INTEGER NOT NULL DEFAULT 1,
        data        TEXT NOT NULL,              -- all profile settings, as JSON
        created_at  TEXT NOT NULL,
        updated_at  TEXT NOT NULL
    );

    CREATE TABLE products (
        id                   INTEGER PRIMARY KEY AUTOINCREMENT,
        name                 TEXT NOT NULL,
        brand                TEXT NOT NULL DEFAULT '',
        category             TEXT NOT NULL DEFAULT '',
        retailer             TEXT NOT NULL DEFAULT '',
        url                  TEXT NOT NULL DEFAULT '',
        image                TEXT NOT NULL DEFAULT '',
        condition            TEXT NOT NULL DEFAULT 'New',
        quantity_amount      REAL,
        quantity_unit        TEXT,
        quantity_text        TEXT NOT NULL DEFAULT '',
        source               TEXT NOT NULL DEFAULT 'manual',
        retailer_product_id  TEXT NOT NULL DEFAULT '',
        notes                TEXT NOT NULL DEFAULT '',
        created_at           TEXT NOT NULL
    );

    CREATE TABLE price_observations (
        id               INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id       INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
        observed_at      TEXT NOT NULL,
        price            REAL NOT NULL,
        reference_price  REAL,
        shipping         REAL,
        coupon           REAL,
        in_stock         INTEGER,               -- 1 yes, 0 no, NULL unknown
        source           TEXT NOT NULL DEFAULT 'manual'
    );
    CREATE INDEX idx_obs_product ON price_observations(product_id, observed_at);

    CREATE TABLE settings (
        key    TEXT PRIMARY KEY,
        value  TEXT NOT NULL                    -- JSON
    );
    """,
]


def connect(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Open (and if needed create or upgrade) the database."""
    if db_path is None:
        paths.ensure_dirs()
        db_path = paths.DB_PATH
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    migrate(conn)
    return conn


def migrate(conn: sqlite3.Connection) -> None:
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    for version, script in enumerate(MIGRATIONS, start=1):
        if version > current:
            with conn:
                conn.executescript(script)
                conn.execute(f"PRAGMA user_version = {version}")

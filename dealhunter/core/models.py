"""
The main "things" Deal Hunter works with.

    SearchProfile    - what to look for and which deals count (fully user-defined)
    Product          - one product at one retailer
    PriceObservation - one recorded price check of a product (builds the history)

The "source" fields record where every price came from:
    "manual"        typed in by you
    "sample"        demonstration data (always shown with a SAMPLE label)
    "api:<name>"    retrieved from a retailer's official API
    "feed:<name>"   posted by shoppers on a deal site (e.g. feed:slickdeals)
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone

CONDITIONS = ["New", "Open box", "Refurbished", "Used", "Unknown"]
SOURCE_MANUAL = "manual"
SOURCE_SAMPLE = "sample"


def now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def source_label(source: str) -> str:
    if source == SOURCE_SAMPLE:
        return "SAMPLE"
    if source == SOURCE_MANUAL:
        return "Manual entry"
    if source.startswith("feed:"):
        return f"Posted on {source[5:].capitalize()}"
    if source.startswith("api:"):
        return f"Retrieved from {source[4:]}"
    return source


@dataclass
class SearchProfile:
    name: str
    id: int | None = None
    active: bool = True

    # What to look for (empty list = no restriction)
    keywords: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    preferred_brands: list[str] = field(default_factory=list)
    only_preferred_brands: bool = False
    excluded_brands: list[str] = field(default_factory=list)
    retailers: list[str] = field(default_factory=list)
    conditions: list[str] = field(default_factory=list)   # empty = any condition

    # Price rules (None = no limit)
    min_discount_pct: float = 0.0
    include_unknown_discount: bool = True   # deals whose discount isn't known (e.g. deal-site posts)
    discount_basis: str = "verified"     # "verified" (history-checked) or "claimed"
    max_price: float | None = None
    max_unit_price: float | None = None
    unit_price_unit: str | None = None   # e.g. "lb"
    include_unknown_unit_price: bool = False
    max_shipping: float | None = None
    free_shipping_only: bool = False
    min_deal_score: int = 0
    only_at_historical_low: bool = False

    # Notifications & schedule (used from Phase 3)
    notify_enabled: bool = True
    notify_min_score: int = 85
    check_interval_minutes: int = 360

    def to_dict(self) -> dict:
        data = asdict(self)
        data.pop("id")
        return data

    @classmethod
    def from_dict(cls, data: dict, profile_id: int | None = None) -> "SearchProfile":
        known = {f.name for f in fields(cls)}
        clean = {k: v for k, v in data.items() if k in known and k != "id"}
        return cls(id=profile_id, **clean)

    def summary(self, currency: str = "$") -> str:
        parts = []
        if self.min_discount_pct:
            parts.append(f"{self.min_discount_pct:g}%+ off")
        if self.max_price is not None:
            parts.append(f"under {currency}{self.max_price:,.2f}")
        if self.max_unit_price is not None and self.unit_price_unit:
            parts.append(f"≤ {currency}{self.max_unit_price:g}/{self.unit_price_unit}")
        if self.min_deal_score:
            parts.append(f"score {self.min_deal_score}+")
        return ", ".join(parts) or "No price limits"


@dataclass
class Product:
    name: str
    id: int | None = None
    brand: str = ""
    category: str = ""
    retailer: str = ""
    url: str = ""
    image: str = ""                     # local image file path or image URL
    condition: str = "New"
    quantity_amount: float | None = None
    quantity_unit: str | None = None
    quantity_text: str = ""             # e.g. "24 x 5.5 oz" as written on the package
    source: str = SOURCE_MANUAL
    retailer_product_id: str = ""
    notes: str = ""
    created_at: datetime = field(default_factory=now_utc)

    @property
    def is_sample(self) -> bool:
        return self.source == SOURCE_SAMPLE


@dataclass
class PriceObservation:
    product_id: int
    price: float
    id: int | None = None
    observed_at: datetime = field(default_factory=now_utc)
    reference_price: float | None = None   # the retailer's "was"/list price
    shipping: float | None = 0.0
    coupon: float | None = 0.0
    in_stock: bool | None = None           # None = unknown
    source: str = SOURCE_MANUAL

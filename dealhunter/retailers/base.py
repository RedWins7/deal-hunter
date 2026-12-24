"""
The template every retailer integration follows.

Each retailer lives in its own file in this folder (for example bestbuy.py)
and contains one class based on RetailerConnector. The file ends with:

    CONNECTOR = MyRetailerConnector

The registry finds these files automatically. If one retailer breaks, the
error is caught and reported for that retailer only; the rest keep working.

Every connector must state honestly whether it has been tested against the
real retailer ("tested") or not yet ("untested").
"""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass

log = logging.getLogger(__name__)

STATUS_MANUAL = "manual"
STATUS_UNTESTED = "untested"
STATUS_TESTED = "tested"
STATUS_FAILING = "failing"


@dataclass
class RetailerOffer:
    """A product as a retailer returned it, in a standard format."""
    name: str
    price: float
    url: str
    retailer: str
    reference_price: float | None = None
    shipping: float | None = None
    coupon: float | None = None
    in_stock: bool | None = None
    brand: str = ""
    category: str = ""
    image_url: str = ""
    condition: str = "New"
    quantity_text: str = ""
    retailer_product_id: str = ""


class RetailerError(Exception):
    """Raised by a connector when the retailer can't be reached or answers badly."""


class RetailerConnector(ABC):
    id: str = ""                    # short name, e.g. "bestbuy"
    name: str = ""                  # shown to the user, e.g. "Best Buy"
    website: str = ""
    status: str = STATUS_UNTESTED
    requires_api_key: bool = False
    access_method: str = ""         # e.g. "Official Best Buy Products API"
    source_label: str = ""          # how its prices are labelled, e.g. "Posted on Slickdeals"
    searches: bool = True           # False for connectors that never search (manual entry)
    min_seconds_between_requests: float = 1.0

    def __init__(self):
        self._last_request = 0.0

    def wait_for_rate_limit(self) -> None:
        """Pause if needed, so we never call a retailer faster than it allows."""
        wait = self.min_seconds_between_requests - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()

    @abstractmethod
    def search(self, query: str, max_results: int = 25) -> list[RetailerOffer]:
        """Search the retailer for a keyword and return offers."""

    def safe_search(self, query: str, max_results: int = 25) -> tuple[list[RetailerOffer], str | None]:
        """Like search(), but never crashes the app: returns (offers, error message)."""
        try:
            return self.search(query, max_results), None
        except Exception as exc:     # deliberately broad: one retailer must not break the app
            log.exception("Retailer %s failed for query %r", self.id, query)
            return [], f"{self.name}: {exc}"

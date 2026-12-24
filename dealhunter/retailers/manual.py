"""
Manual entry: products and prices that you type in yourself.

This works for ANY store, including stores that have no official API.
It doesn't search the internet; it exists so manual entries appear in the
retailer list alongside the real integrations added in later phases.
"""

from .base import STATUS_MANUAL, RetailerConnector, RetailerOffer


class ManualEntryConnector(RetailerConnector):
    id = "manual"
    name = "Manual entry (any store)"
    status = STATUS_MANUAL
    access_method = "You type in the product and price yourself"
    min_seconds_between_requests = 0
    searches = False

    def search(self, query: str, max_results: int = 25) -> list[RetailerOffer]:
        return []


CONNECTOR = ManualEntryConnector

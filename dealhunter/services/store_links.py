"""
Stores Deal Hunter can't search by itself (they don't allow automatic visits),
opened in YOUR web browser with your keywords already searched.

These are only links: the app never reads or collects anything from these pages.
"""

from __future__ import annotations

import urllib.parse
from dataclasses import dataclass


@dataclass(frozen=True)
class StoreLink:
    id: str
    name: str
    template: str            # {q} is replaced by the search words

    def url(self, query: str) -> str:
        return self.template.format(q=urllib.parse.quote_plus(query))


STORES: list[StoreLink] = [
    StoreLink("google", "Google Shopping", "https://www.google.com/search?tbm=shop&q={q}"),
    StoreLink("amazon", "Amazon", "https://www.amazon.com/s?k={q}"),
    StoreLink("walmart", "Walmart", "https://www.walmart.com/search?q={q}"),
    StoreLink("target", "Target", "https://www.target.com/s?searchTerm={q}"),
    StoreLink("costco", "Costco", "https://www.costco.com/CatalogSearch?keyword={q}"),
    StoreLink("bestbuy", "Best Buy", "https://www.bestbuy.com/site/searchpage.jsp?st={q}"),
    StoreLink("ebay", "eBay", "https://www.ebay.com/sch/i.html?_nkw={q}"),
    StoreLink("homedepot", "Home Depot", "https://www.homedepot.com/s/{q}"),
    StoreLink("chewy", "Chewy", "https://www.chewy.com/s?query={q}"),
    StoreLink("kroger", "Kroger", "https://www.kroger.com/search?query={q}"),
    StoreLink("newegg", "Newegg", "https://www.newegg.com/p/pl?d={q}"),
]
DEFAULT_ON = ["google", "amazon", "walmart", "target", "costco", "ebay"]


def chosen(settings) -> list[StoreLink]:
    ids = settings.get("browser_stores")
    if ids is None:
        ids = DEFAULT_ON
    return [s for s in STORES if s.id in ids]

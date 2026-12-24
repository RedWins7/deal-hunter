"""
"Search for deals": runs your active profiles' keywords through every store
connection, then saves what comes back as products with real price checks.

Split in two so the app never freezes:
    run_searches()  - network only, safe to run in a background thread
    save_results()  - writes to the database, run on the main thread
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable

from ..core.models import PriceObservation, Product, SearchProfile
from ..core.quantity_parser import parse_quantity
from ..retailers.base import RetailerConnector, RetailerOffer

MAX_QUERIES_PER_PROFILE = 4
MAX_RESULTS_PER_QUERY = 25
MAX_DETAIL_PAGES = 150          # per store and search: deal pages opened to check expiry and list price
MAX_DEAL_AGE = timedelta(days=60)


def queries_for(profiles: list[SearchProfile]) -> list[str]:
    """The searches to run: each active profile's keywords (or its name), without repeats."""
    return list(query_groups(profiles))


def query_groups(profiles: list[SearchProfile]) -> dict[str, str]:
    """Each search -> the profile it's for."""
    seen, result = set(), {}
    for p in profiles:
        if not p.active:
            continue
        words = [k.strip() for k in p.keywords if k.strip()] or [p.name.strip()]
        for w in words[:MAX_QUERIES_PER_PROFILE]:
            if w and w.lower() not in seen:
                seen.add(w.lower())
                result[w] = p.name
    return result


def source_for(connector: RetailerConnector) -> str:
    kind = "feed" if connector.source_label.startswith("Posted") else "api"
    return f"{kind}:{connector.id}"


@dataclass
class SourceResult:
    connector_id: str
    name: str
    offers: list[RetailerOffer] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    searched: int = 0
    ended: list[str] = field(default_factory=list)      # keys of deals found to have expired


@dataclass
class SearchReport:
    results: list[SourceResult]
    new_products: int = 0
    updated_prices: int = 0
    removed_ended: int = 0
    cancelled: bool = False

    @property
    def offers(self) -> int:
        return sum(len(r.offers) for r in self.results)

    @property
    def failed_sources(self) -> list[SourceResult]:
        return [r for r in self.results if r.errors and not r.offers]


def _wanted(offer: RetailerOffer, profiles: list[SearchProfile]) -> bool:
    from .deal_engine import profile_wants
    probe = Product(name=offer.name, brand=offer.brand, category=offer.category, retailer=offer.retailer,
                    condition=offer.condition or "New")
    return any(p.active and profile_wants(p, probe) for p in profiles)


def _check_details(c: RetailerConnector, r: SourceResult, profiles, progress, cancelled) -> None:
    """Open the deal pages of offers a profile wants; drop the ones that have ended or are old."""
    todo = [o for o in r.offers if _wanted(o, profiles)][:MAX_DETAIL_PAGES] if profiles else []
    keep, now = [], datetime.now(timezone.utc)
    checked = set()
    for i, o in enumerate(todo):
        if cancelled():
            break
        if progress:
            progress(i, len(todo), f"{c.name}: checking deal {i + 1} of {len(todo)}")
        _, error = c.safe_details(o)
        checked.add(id(o))
        if error and ("refused" in error or "doesn't allow" in error):
            r.errors.append(error)
            break
        key = o.retailer_product_id or o.url
        if o.expired or (o.posted_at and now - o.posted_at > MAX_DEAL_AGE):
            r.ended.append(key)
        else:
            keep.append(o)
    # Offers no profile wants are kept unchecked (they stay hidden unless you choose "All").
    r.offers = keep + [o for o in r.offers if id(o) not in checked]


def run_searches(connectors: list[RetailerConnector], queries: list[str] | dict[str, str],
                 progress: Callable[[int, int, str], None] | None = None,
                 cancelled: Callable[[], bool] = lambda: False,
                 profiles: list[SearchProfile] | None = None) -> list[SourceResult]:
    """Ask every connector for every query. One failing store never stops the others."""
    active = [c for c in connectors if c.searches]
    total, done = len(active) * len(queries), 0
    results = []
    for c in active:
        r = SourceResult(c.id, c.name)
        results.append(r)
        for q in queries:
            if cancelled():
                return results
            if progress:
                progress(done, total, f"{c.name}: {q}")
            offers, error = c.safe_search(q, MAX_RESULTS_PER_QUERY)
            r.searched += 1
            if error:
                r.errors.append(error.removeprefix(f"{c.name}: "))
                if "refused" in error or "doesn't allow" in error:
                    break                      # the site said no: stop asking it
            seen = {o.retailer_product_id or o.url for o in r.offers}
            r.offers += [o for o in offers if (o.retailer_product_id or o.url) not in seen]
            done += 1
        if c.has_details and not cancelled():
            _check_details(c, r, profiles, progress, cancelled)
    if progress:
        progress(total, total, "")
    return results


def save_results(ctx, results: list[SourceResult]) -> SearchReport:
    """Store every offer: new products are added, known ones get a new price check if it changed."""
    report = SearchReport(results)
    by_id = {c.id: c for c in ctx.connectors}
    for r in results:
        connector = by_id.get(r.connector_id)
        if connector is None:
            continue
        source = source_for(connector)
        for key in r.ended:
            gone = ctx.products.find_external(source, key)
            if gone is not None:
                ctx.products.delete(gone.id)
                report.removed_ended += 1
        for o in r.offers:
            key = o.retailer_product_id or o.url
            product = ctx.products.find_external(source, key)
            if product is None:
                qty = parse_quantity(o.quantity_text or o.name, ctx.catalog)
                if qty and qty.confidence == "low":
                    qty = None              # a guess (e.g. "4GB" RAM in a laptop): no unit price beats a wrong one
                if o.expired:
                    continue
                product = ctx.products.save(Product(
                    name=o.name, brand=o.brand, category=o.category, retailer=o.retailer,
                    url=o.url, image=o.image_url, condition=o.condition or "New",
                    quantity_amount=qty.amount if qty else None, quantity_unit=qty.unit if qty else None,
                    quantity_text=o.quantity_text if qty else "", source=source, retailer_product_id=key))
                report.new_products += 1
            else:
                last = ctx.products.observations(product.id)
                if last and last[-1].price == o.price and last[-1].reference_price == o.reference_price:
                    continue                    # same price as last time: nothing new to record
            ctx.products.add_observation(PriceObservation(
                product_id=product.id, price=o.price, reference_price=o.reference_price,
                shipping=o.shipping, coupon=o.coupon, in_stock=o.in_stock, source=source))
            report.updated_prices += 1
    return report

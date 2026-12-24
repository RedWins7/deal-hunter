"""
The Deal Engine: turns stored products + price history into scored deals,
and decides which deals match each search profile and each dashboard filter.

It contains no screens and no SQL, so it's easy to test.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from ..core.models import PriceObservation, Product, SearchProfile
from ..core.pricing import (PricePoint, PriceStats, ReferenceCheck, check_reference_price,
                            compute_stats, discount_pct, effective_price, verified_discount_pct)
from ..core.scoring import DealScore, score_deal
from ..core.units import Unit, UnitCatalog


@dataclass
class Deal:
    product: Product
    latest: PriceObservation
    stats: PriceStats
    total_price: float                       # price + shipping - coupon
    claimed_discount: float | None           # vs. retailer's "was" price
    verified_discount: float | None          # vs. usual observed price
    reference_check: ReferenceCheck
    unit_price: float | None                 # in the family's display unit
    unit: Unit | None
    score: DealScore
    matching_profiles: list[int] = field(default_factory=list)

    @property
    def price(self) -> float:
        return self.latest.price

    @property
    def is_sample(self) -> bool:
        return self.product.is_sample

    @property
    def at_historical_low(self) -> bool:
        return self.stats.lowest is not None and self.price <= self.stats.lowest

    def discount_for(self, basis: str) -> float | None:
        """
        'claimed'  -> the retailer's advertised discount
        'verified' -> discount vs. the usual price when we have history; otherwise the
                      claimed discount, but 0 if that claim looks inflated
        """
        if basis == "claimed":
            return self.claimed_discount
        if self.verified_discount is not None:
            return self.verified_discount
        if self.reference_check.inflated:
            return 0.0
        return self.claimed_discount

    def unit_price_in(self, catalog: UnitCatalog, unit_key: str | None) -> float | None:
        result = catalog.unit_price(self.total_price, self.product.quantity_amount,
                                    self.product.quantity_unit, unit_key)
        return result[0] if result else None


def _lower_set(values: list[str]) -> set[str]:
    return {v.strip().lower() for v in values if v and v.strip()}


def profile_wants(profile: SearchProfile, product: Product) -> bool:
    """Is this the KIND of product the profile is about (keywords, category, brand, store, condition)?"""
    p = product
    text = f"{p.name} {p.brand} {p.category}".lower()
    keywords = _lower_set(profile.keywords)
    categories = _lower_set(profile.categories)
    if keywords or categories:
        keyword_hit = any(k in text for k in keywords)
        category_hit = p.category.strip().lower() in categories
        if not (keyword_hit or category_hit):
            return False
    brand = p.brand.strip().lower()
    if brand and brand in _lower_set(profile.excluded_brands):
        return False
    if profile.only_preferred_brands and profile.preferred_brands:
        if brand not in _lower_set(profile.preferred_brands):
            return False
    retailers = _lower_set(profile.retailers)
    if retailers and p.retailer.strip().lower() not in retailers:
        return False
    if profile.conditions and p.condition not in profile.conditions:
        return False
    return True


def why_not_a_deal(profile: SearchProfile, deal: Deal, catalog: UnitCatalog, currency: str = "$") -> str | None:
    """
    For a product the profile wants: the first price rule it fails, in a few words
    (e.g. "not 40%+ off"), or None if it passes every rule.
    """
    if profile.min_discount_pct:
        discount = deal.discount_for(profile.discount_basis)
        if discount is None:
            if not profile.include_unknown_discount:
                return f"not {profile.min_discount_pct:g}%+ off"
        elif discount < profile.min_discount_pct:
            return f"not {profile.min_discount_pct:g}%+ off"
    if profile.max_price is not None and deal.total_price > profile.max_price:
        return f"not under {currency}{profile.max_price:,.2f}"
    if profile.max_unit_price is not None and profile.unit_price_unit:
        unit_price = deal.unit_price_in(catalog, profile.unit_price_unit)
        if unit_price is None:
            if not profile.include_unknown_unit_price:
                return "no comparable size"
        elif unit_price > profile.max_unit_price:
            return f"not under {currency}{profile.max_unit_price:g}/{profile.unit_price_unit}"
    shipping = deal.latest.shipping or 0.0
    if profile.free_shipping_only and shipping > 0:
        return "not free shipping"
    if profile.max_shipping is not None and shipping > profile.max_shipping:
        return "shipping too high"
    if deal.score.score < profile.min_deal_score:
        return f"score under {profile.min_deal_score}"
    if profile.only_at_historical_low and not deal.at_historical_low:
        return "not at lowest price"
    return None


def profile_matches(profile: SearchProfile, deal: Deal, catalog: UnitCatalog) -> bool:
    """Does this deal satisfy every rule of the profile?"""
    return profile_wants(profile, deal.product) and why_not_a_deal(profile, deal, catalog) is None


@dataclass
class ProfileReport:
    """How a profile is doing: its deals, and the products it wants that aren't deals yet."""
    deals: int
    near_misses: int            # products of the right kind that fail a price rule
    main_reason: str = ""       # the most common reason, e.g. "not 40%+ off"


def profile_report(profile: SearchProfile, deals: list[Deal], catalog: UnitCatalog,
                   currency: str = "$") -> ProfileReport:
    from collections import Counter
    matched, reasons = 0, Counter()
    for d in deals:
        if not profile_wants(profile, d.product):
            continue
        reason = why_not_a_deal(profile, d, catalog, currency)
        if reason is None:
            matched += 1
        else:
            reasons[reason] += 1
    main = reasons.most_common(1)[0][0] if reasons else ""
    return ProfileReport(matched, sum(reasons.values()), main)


@dataclass
class QuickFilters:
    """The filters at the top of the dashboard (on top of any selected profile)."""
    min_discount: float = 0.0
    discount_basis: str = "verified"
    max_price: float | None = None
    min_score: int = 0
    retailer: str = ""
    brand: str = ""
    condition: str = ""
    text: str = ""
    free_shipping_only: bool = False
    at_historical_low_only: bool = False
    show_sample: bool = True


def apply_quick_filters(deals: list[Deal], f: QuickFilters) -> list[Deal]:
    result = []
    for d in deals:
        if not f.show_sample and d.is_sample:
            continue
        if f.min_discount:
            disc = d.discount_for(f.discount_basis)
            if disc is None or disc < f.min_discount:
                continue
        if f.max_price is not None and d.total_price > f.max_price:
            continue
        if d.score.score < f.min_score:
            continue
        if f.retailer and d.product.retailer.lower() != f.retailer.lower():
            continue
        if f.brand and f.brand.lower() not in d.product.brand.lower():
            continue
        if f.condition and d.product.condition != f.condition:
            continue
        if f.text:
            hay = f"{d.product.name} {d.product.brand} {d.product.category} {d.product.retailer}".lower()
            if not all(word in hay for word in f.text.lower().split()):
                continue
        if f.free_shipping_only and (d.latest.shipping or 0) > 0:
            continue
        if f.at_historical_low_only and not d.at_historical_low:
            continue
        result.append(d)
    return result


VIEW_ACTIVE = "active"     # deals matching any ACTIVE profile (the default)
VIEW_ALL = "all"           # every product, ignoring profiles


@dataclass
class ProfileView:
    deals: list[Deal]
    hidden: int = 0            # products left out because no active profile matches them
    reason: str = ""           # "" | "no_profiles" | "all_off"
    near_misses: int = 0       # of the hidden: the right kind of product, but not a deal by the rules


def deals_for_view(deals: list[Deal], profiles: list[SearchProfile], view) -> ProfileView:
    """
    Which deals the dashboard shows for a profile choice:
      VIEW_ACTIVE  - deals matching at least one ACTIVE profile. Turning a profile
                     off hides its deals. With no profiles at all, everything shows.
      VIEW_ALL     - every product
      <profile id> - deals matching that one profile
    """
    if view == VIEW_ALL:
        return ProfileView(list(deals))
    if view == VIEW_ACTIVE:
        if not profiles:
            return ProfileView(list(deals), reason="no_profiles")
        active = {p.id for p in profiles if p.active}
        if not active:
            return ProfileView([], hidden=len(deals), reason="all_off")
        shown = [d for d in deals if active & set(d.matching_profiles)]
        on = [p for p in profiles if p.active]
        near = sum(1 for d in deals if not (active & set(d.matching_profiles))
                   and any(profile_wants(p, d.product) for p in on))
        return ProfileView(shown, hidden=len(deals) - len(shown), near_misses=near)
    shown = [d for d in deals if view in d.matching_profiles]
    chosen = [p for p in profiles if p.id == view]
    near = sum(1 for d in deals if view not in d.matching_profiles
               and any(profile_wants(p, d.product) for p in chosen))
    return ProfileView(shown, hidden=len(deals) - len(shown), near_misses=near)


def evaluate(products: list[Product], observations: dict[int, list[PriceObservation]],
             profiles: list[SearchProfile], catalog: UnitCatalog, currency: str = "$",
             now: datetime | None = None) -> list[Deal]:
    """Score every product that has at least one recorded price."""
    # Pass 1: price stats and unit prices
    prepared = []
    for product in products:
        obs = observations.get(product.id or -1, [])
        if not obs:
            continue
        latest = obs[-1]
        stats = compute_stats([PricePoint(o.observed_at, o.price) for o in obs])
        total = effective_price(latest.price, latest.shipping, latest.coupon)
        up = catalog.unit_price(total, product.quantity_amount, product.quantity_unit)
        prepared.append((product, latest, stats, total, up))

    # Group unit prices by (category, unit family) so we compare like with like
    groups: dict[tuple[str, str], list[tuple[int, float]]] = {}
    for product, _, _, _, up in prepared:
        if up:
            key = (product.category.strip().lower(), up[1].family)
            groups.setdefault(key, []).append((product.id, up[0]))

    # Pass 2: scores and profile matches
    deals: list[Deal] = []
    for product, latest, stats, total, up in prepared:
        ref_check = check_reference_price(latest.price, latest.reference_price, stats, now, currency)
        unit_price, unit = (up if up else (None, None))
        comparables = []
        if up:
            key = (product.category.strip().lower(), up[1].family)
            comparables = [v for pid, v in groups.get(key, []) if pid != product.id]
        score = score_deal(
            price=latest.price, reference_price=latest.reference_price,
            shipping=latest.shipping, coupon=latest.coupon, in_stock=latest.in_stock,
            stats=stats, reference_check=ref_check, unit_price=unit_price,
            comparable_unit_prices=comparables, unit_label=unit.key if unit else "",
            currency=currency)
        deal = Deal(
            product=product, latest=latest, stats=stats, total_price=total,
            claimed_discount=discount_pct(latest.price, latest.reference_price),
            verified_discount=verified_discount_pct(latest.price, stats),
            reference_check=ref_check, unit_price=unit_price, unit=unit, score=score)
        deal.matching_profiles = [p.id for p in profiles if p.id is not None and profile_matches(p, deal, catalog)]
        deals.append(deal)
    return deals

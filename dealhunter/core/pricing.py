"""
Price math: discounts, total cost, price history statistics, and checks for
misleading "was" prices.

Important idea: a retailer's claimed original price ("reference price") is
NOT trusted blindly. We compare it with the prices we've actually seen.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta


def effective_price(price: float, shipping: float | None = 0.0, coupon: float | None = 0.0) -> float:
    """What you actually pay: price + shipping - coupon (never below zero)."""
    return max(0.0, price + (shipping or 0.0) - (coupon or 0.0))


def discount_pct(price: float | None, reference: float | None) -> float | None:
    """
    Percent off a reference price. 29.99 -> 6.19 gives about 79.4.
    Returns None when there's no usable reference price.
    """
    if price is None or reference is None or reference <= 0:
        return None
    if price >= reference:
        return 0.0
    return (reference - price) / reference * 100.0


@dataclass
class PricePoint:
    """One recorded price check (the minimum the statistics need)."""
    observed_at: datetime
    price: float


@dataclass
class PriceStats:
    """Summary of a product's price history. 'prior' = before the newest check."""
    count: int = 0
    current: float | None = None
    previous: float | None = None
    lowest: float | None = None
    highest: float | None = None
    average: float | None = None
    median: float | None = None
    first_seen: datetime | None = None
    last_checked: datetime | None = None
    prior_count: int = 0
    prior_lowest: float | None = None
    prior_highest: float | None = None
    prior_median: float | None = None
    prior_points: list[PricePoint] = field(default_factory=list)

    @property
    def days_tracked(self) -> int:
        if not self.first_seen or not self.last_checked:
            return 0
        return (self.last_checked - self.first_seen).days

    @property
    def history_level(self) -> str:
        """
        'none'    - only one price check, so nothing to compare with
        'limited' - a few checks, or less than two weeks of tracking
        'good'    - enough history to judge the price with confidence
        """
        if self.prior_count == 0:
            return "none"
        if self.prior_count < 4 or self.days_tracked < 14:
            return "limited"
        return "good"


def compute_stats(points: list[PricePoint]) -> PriceStats:
    """Statistics for a list of price checks (any order)."""
    if not points:
        return PriceStats()
    ordered = sorted(points, key=lambda p: p.observed_at)
    prices = [p.price for p in ordered]
    prior = ordered[:-1]
    prior_prices = [p.price for p in prior]
    return PriceStats(
        count=len(ordered),
        current=prices[-1],
        previous=prices[-2] if len(prices) > 1 else None,
        lowest=min(prices),
        highest=max(prices),
        average=sum(prices) / len(prices),
        median=statistics.median(prices),
        first_seen=ordered[0].observed_at,
        last_checked=ordered[-1].observed_at,
        prior_count=len(prior),
        prior_lowest=min(prior_prices) if prior_prices else None,
        prior_highest=max(prior_prices) if prior_prices else None,
        prior_median=statistics.median(prior_prices) if prior_prices else None,
        prior_points=prior,
    )


def verified_discount_pct(price: float, stats: PriceStats) -> float | None:
    """
    Discount compared with the product's USUAL price (the median of earlier
    checks), not the retailer's claim. None if there's no earlier price yet.
    """
    if stats.prior_median is None:
        return None
    return discount_pct(price, stats.prior_median)


@dataclass
class ReferenceCheck:
    inflated: bool = False
    warnings: list[str] = field(default_factory=list)


def check_reference_price(price: float, reference: float | None, stats: PriceStats,
                          now: datetime | None = None, currency: str = "$") -> ReferenceCheck:
    """
    Look for signs that the advertised discount is misleading:

    1. The "was" price is higher than any price we've ever actually seen.
    2. The price was raised shortly before this "sale" (a classic trick).
    """
    result = ReferenceCheck()
    if reference is None or reference <= price:
        return result

    # Rule 1: reference above everything we've observed (needs 2+ earlier checks)
    if stats.prior_count >= 2 and stats.prior_highest is not None:
        if reference > stats.prior_highest * 1.05:
            result.inflated = True
            result.warnings.append(
                f"The retailer's 'was' price ({currency}{reference:,.2f}) is higher than any price "
                f"Deal Hunter has seen for this product (highest seen: {currency}{stats.prior_highest:,.2f})."
            )

    # Rule 2: price jumped up 20%+ in the 14 days before this check
    if stats.prior_count >= 3 and stats.prior_median and stats.last_checked:
        now = now or stats.last_checked
        recent = [p for p in stats.prior_points if now - p.observed_at <= timedelta(days=14)]
        older = [p.price for p in stats.prior_points if now - p.observed_at > timedelta(days=14)]
        if recent and older:
            older_median = statistics.median(older)
            peak = max(p.price for p in recent)
            if peak >= older_median * 1.20:
                result.inflated = True
                result.warnings.append(
                    f"The price was raised to {currency}{peak:,.2f} shortly before this sale "
                    f"(it was usually about {currency}{older_median:,.2f})."
                )
    return result

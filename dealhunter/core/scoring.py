"""
Deal Score: a number from 0 to 100 that says how good a deal really is.

The score is built from several parts. Each part gets a value between 0 and 1
and has a weight (how much it counts):

    Real discount vs. usual price ........ 35
    Unit price vs. similar products ...... 20
    Near the lowest price ever seen ...... 15
    Retailer's claimed discount .......... 15   (counts much less if it looks inflated)
    Total cost (shipping & coupons) ...... 10
    Availability ......................... 5

A part we can't calculate (for example, no history yet) is left out, and the
remaining parts are scaled up to 100. Because a score without history is less
certain, it is capped: at most 75 with no history and 90 with limited history.
So a genuine low price beats a big but inflated "was" price.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .pricing import PriceStats, ReferenceCheck, discount_pct

WEIGHTS = {
    "real_discount": 35,
    "unit_price": 20,
    "near_low": 15,
    "claimed_discount": 15,
    "total_cost": 10,
    "availability": 5,
}

LABELS = {
    "real_discount": "Real discount vs. usual price",
    "unit_price": "Unit price vs. similar products",
    "near_low": "Near the lowest price seen",
    "claimed_discount": "Retailer's claimed discount",
    "total_cost": "Shipping & coupons",
    "availability": "Availability",
}

SCORE_CAPS = {"none": 75, "limited": 90, "good": 100}
# The parts that say something about the PRICE itself. Without any of them (only shipping
# and stock are known), the app can't tell whether it's a good deal.
PRICE_EVIDENCE = {"real_discount", "unit_price", "near_low", "claimed_discount"}
NO_EVIDENCE_CAP = 50


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


@dataclass
class ScoreComponent:
    key: str
    weight: int
    value: float | None          # 0..1, or None if it couldn't be calculated
    note: str = ""

    @property
    def label(self) -> str:
        return LABELS[self.key]


@dataclass
class DealScore:
    score: int
    components: list[ScoreComponent] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)      # good things, in plain words
    warnings: list[str] = field(default_factory=list)     # cautions, in plain words
    cap: int = 100
    history_level: str = "none"

    @property
    def rating(self) -> str:
        if self.score >= 90:
            return "Exceptional"
        if self.score >= 75:
            return "Great"
        if self.score >= 60:
            return "Good"
        if self.score >= 40:
            return "Fair"
        return "Weak"


def score_deal(
    price: float,
    reference_price: float | None,
    shipping: float | None,
    coupon: float | None,
    in_stock: bool | None,
    stats: PriceStats,
    reference_check: ReferenceCheck,
    unit_price: float | None = None,
    comparable_unit_prices: list[float] | None = None,
    unit_label: str = "",
    currency: str = "$",
) -> DealScore:
    comps: list[ScoreComponent] = []
    reasons: list[str] = []
    warnings: list[str] = list(reference_check.warnings)

    # 1) Real discount vs. the usual (median) price we've observed
    if stats.prior_median:
        real = discount_pct(price, stats.prior_median) or 0.0
        value = _clamp(real / 60.0)          # 60% below usual = full marks
        comps.append(ScoreComponent("real_discount", WEIGHTS["real_discount"], value,
                                    f"{real:.0f}% below the usual {currency}{stats.prior_median:,.2f}"))
        if real >= 5:
            reasons.append(f"{real:.0f}% below its usual price of {currency}{stats.prior_median:,.2f}")
        elif price > stats.prior_median * 1.02:
            warnings.append(f"Price is ABOVE its usual price of {currency}{stats.prior_median:,.2f}")
    else:
        comps.append(ScoreComponent("real_discount", WEIGHTS["real_discount"], None,
                                    "No earlier prices recorded yet"))

    # 2) Unit price vs. similar products (same category and kind of unit)
    others = [u for u in (comparable_unit_prices or []) if u and u > 0]
    if unit_price is not None and len(others) >= 2:
        cheaper_than = sum(1 for u in others if u > unit_price)
        value = cheaper_than / len(others)
        comps.append(ScoreComponent("unit_price", WEIGHTS["unit_price"], value,
                                    f"Cheaper per {unit_label} than {cheaper_than} of {len(others)} similar products"))
        if value >= 0.5:
            reasons.append(f"Cheaper per {unit_label} than {cheaper_than} of {len(others)} similar products")
    else:
        note = ("Needs at least 2 similar products with a known size to compare" if unit_price is not None
                else "Unit price unknown")
        comps.append(ScoreComponent("unit_price", WEIGHTS["unit_price"], None, note))

    # 3) How close to the lowest price we've seen
    if stats.prior_lowest is not None:
        if price <= stats.prior_lowest:
            value = 1.0
            note = "Lowest price seen so far"
            reasons.append(f"Lowest price seen (checked {stats.count} times over {stats.days_tracked} days)")
        elif stats.prior_highest and stats.prior_highest > stats.prior_lowest:
            value = _clamp(1 - (price - stats.prior_lowest) / (stats.prior_highest - stats.prior_lowest))
            note = f"Lowest seen is {currency}{stats.prior_lowest:,.2f}"
        else:
            value = 0.3
            note = f"Lowest seen is {currency}{stats.prior_lowest:,.2f}"
        comps.append(ScoreComponent("near_low", WEIGHTS["near_low"], value, note))
    else:
        comps.append(ScoreComponent("near_low", WEIGHTS["near_low"], None, "No earlier prices recorded yet"))

    # 4) The retailer's claimed discount (trusted less if it looks inflated)
    claimed = discount_pct(price, reference_price)
    if claimed is not None:
        value = _clamp(claimed / 70.0)       # 70% off = full marks
        note = f"{claimed:.0f}% off the retailer's 'was' price"
        if reference_check.inflated:
            value *= 0.3
            note += " (looks inflated, so it counts much less)"
        comps.append(ScoreComponent("claimed_discount", WEIGHTS["claimed_discount"], value, note))
        if claimed >= 10 and not reference_check.inflated:
            reasons.append(f"{claimed:.0f}% off the retailer's listed price of {currency}{reference_price:,.2f}")
    else:
        comps.append(ScoreComponent("claimed_discount", WEIGHTS["claimed_discount"], None,
                                    "No 'was' price given"))

    # 5) Shipping and coupons
    ship = shipping or 0.0
    cpn = coupon or 0.0
    if price > 0:
        value = _clamp(1 - ship / price) if ship > 0 else 1.0
        if cpn > 0:
            value = _clamp(value + min(0.3, cpn / price))
        parts = ["Free shipping" if ship == 0 else f"Shipping {currency}{ship:,.2f}"]
        if cpn > 0:
            parts.append(f"coupon saves {currency}{cpn:,.2f}")
        comps.append(ScoreComponent("total_cost", WEIGHTS["total_cost"], value, ", ".join(parts)))
        if cpn > 0:
            reasons.append(f"Coupon saves an extra {currency}{cpn:,.2f}")
        if ship > 0 and ship >= price * 0.25:
            warnings.append(f"Shipping ({currency}{ship:,.2f}) adds a lot to the cost")

    # 6) Availability
    if in_stock is True:
        comps.append(ScoreComponent("availability", WEIGHTS["availability"], 1.0, "In stock"))
    elif in_stock is False:
        comps.append(ScoreComponent("availability", WEIGHTS["availability"], 0.0, "Out of stock"))
        warnings.append("Out of stock")
    else:
        comps.append(ScoreComponent("availability", WEIGHTS["availability"], 0.6, "Stock unknown"))

    # Combine: only parts we could calculate count, scaled to 100
    usable = [c for c in comps if c.value is not None]
    total_weight = sum(c.weight for c in usable)
    raw = sum(c.weight * c.value for c in usable) / total_weight * 100 if total_weight else 0.0

    level = stats.history_level
    cap = SCORE_CAPS[level]
    if in_stock is False:
        cap = min(cap, 40)
    price_evidence = [c for c in usable if c.key in PRICE_EVIDENCE]
    if not price_evidence:
        cap = min(cap, NO_EVIDENCE_CAP)
    score = int(round(min(raw, cap)))
    if not price_evidence:
        warnings.append(f"Only the price is known: no discount, history or size to compare yet, so the "
                        f"score stays at {NO_EVIDENCE_CAP} or less until Deal Hunter learns more.")
    elif level == "none":
        warnings.append("No price history yet, so the score is capped at 75. It becomes more accurate as prices are recorded.")
    elif level == "limited":
        warnings.append("Limited price history, so the score is capped at 90.")

    return DealScore(score=score, components=comps, reasons=reasons, warnings=warnings,
                     cap=cap, history_level=level)

"""
Starter content offered on first run:

1. Example SEARCH PROFILES (the three from the project plan). These are just
   settings; they contain no prices.
2. SAMPLE PRODUCTS for exploring the app. Every sample product and price is
   marked source="sample", named "[SAMPLE] ...", uses the made-up store names
   "Sample Store A/B" and example.com links, and can be removed in one click
   (Settings -> Remove sample data). Sample prices are invented for
   demonstration only; they are NOT real prices.
"""

from __future__ import annotations

from datetime import timedelta

from ..core.models import SOURCE_SAMPLE, PriceObservation, Product, SearchProfile, now_utc
from .app_context import AppContext


def example_profiles() -> list[SearchProfile]:
    return [
        SearchProfile(
            name="Cat Food",
            keywords=["cat food", "Friskies", "Fancy Feast", "Purina"],
            categories=["Pet Supplies"],
            min_discount_pct=50, max_unit_price=0.60, unit_price_unit="lb"),
        SearchProfile(
            name="Electronics",
            keywords=["monitor", "SSD", "laptop", "graphics card"],
            categories=["Electronics"],
            min_discount_pct=40),
        SearchProfile(
            name="Household",
            keywords=["detergent", "paper towels", "cleaning"],
            categories=["Household"],
            min_discount_pct=70),
    ]


def add_example_profiles(ctx: AppContext) -> int:
    existing = {p.name for p in ctx.profiles.list()}
    added = 0
    for profile in example_profiles():
        if profile.name not in existing:
            ctx.profiles.save(profile)
            added += 1
    return added


# (name, brand, category, retailer, quantity text, condition,
#  [(days ago, price, reference price, shipping, coupon, in stock), ...])
_SAMPLES = [
    ("[SAMPLE] Dry Cat Food, Chicken Recipe 22 lb", "SampleBrand Pets", "Pet Supplies", "Sample Store A",
     "22 lb", "New",
     [(60, 24.99, 29.99, 0, 0, True), (45, 25.49, 29.99, 0, 0, True), (30, 24.99, 29.99, 0, 0, True),
      (15, 25.99, 29.99, 0, 0, True), (0, 6.19, 29.99, 0, 0, True)]),
    ("[SAMPLE] Wet Cat Food Variety Pack 24 x 3 oz cans", "SampleBrand Pets", "Pet Supplies", "Sample Store B",
     "24 x 3 oz", "New",
     [(40, 21.99, 21.99, 0, 0, True), (20, 22.49, 22.49, 0, 0, True), (0, 14.99, 32.99, 0, 0, True)]),
    ("[SAMPLE] Dry Cat Food, Salmon 16 lb", "Example Feline Co", "Pet Supplies", "Sample Store A",
     "16 lb", "New",
     [(0, 18.49, 22.99, 4.99, 0, None)]),
    ("[SAMPLE] 27-inch 1440p Monitor", "DemoTech", "Electronics", "Sample Store B",
     "", "New",
     [(50, 249.99, 299.99, 0, 0, True), (35, 239.99, 299.99, 0, 0, True), (21, 249.99, 299.99, 0, 0, True),
      (10, 349.99, 399.99, 0, 0, True), (0, 199.99, 499.99, 0, 0, True)]),
    ("[SAMPLE] 2TB NVMe SSD", "DemoTech", "Electronics", "Sample Store A",
     "2TB", "New",
     [(30, 129.99, 159.99, 0, 0, True), (14, 119.99, 159.99, 0, 0, True), (0, 79.99, 159.99, 0, 0, True)]),
    ("[SAMPLE] 1TB NVMe SSD", "Example Storage", "Electronics", "Sample Store B",
     "1TB", "Refurbished",
     [(0, 54.99, 89.99, 0, 5.00, True)]),
    ("[SAMPLE] 4TB External Hard Drive", "Example Storage", "Electronics", "Sample Store A",
     "4 TB", "New",
     [(25, 99.99, 119.99, 0, 0, True), (0, 94.99, 119.99, 0, 0, True)]),
    ("[SAMPLE] Laundry Detergent 92 fl oz (64 loads)", "CleanDemo", "Household", "Sample Store B",
     "92 fl oz", "New",
     [(60, 11.99, 11.99, 0, 0, True), (40, 11.99, 11.99, 0, 0, True), (20, 12.49, 12.49, 0, 0, True),
      (0, 2.99, 12.99, 0, 0, True)]),
    ("[SAMPLE] Paper Towels, 12 Rolls", "CleanDemo", "Household", "Sample Store A",
     "12 rolls", "New",
     [(30, 19.99, 24.99, 0, 0, True), (0, 17.99, 24.99, 0, 0, False)]),
    ("[SAMPLE] Paper Towels, 6 Rolls", "Example Home", "Household", "Sample Store B",
     "6 rolls", "New",
     [(0, 8.49, 9.99, 0, 0, True)]),
    ("[SAMPLE] Sparkling Water 12 pack 12 fl oz", "Example Drinks", "Groceries", "Sample Store A",
     "12 x 12 fl oz", "New",
     [(0, 1.49, 14.99, 0, 0, True)]),
]


def add_sample_data(ctx: AppContext) -> int:
    """Add the sample products (skips any already there). Returns how many were added."""
    from ..core.quantity_parser import parse_quantity

    existing = {p.name for p in ctx.products.list() if p.is_sample}
    now = now_utc()
    added = 0
    for name, brand, category, retailer, qty, condition, history in _SAMPLES:
        if name in existing:
            continue
        parsed = parse_quantity(qty, ctx.catalog) if qty else None
        slug = "".join(ch if ch.isalnum() else "-" for ch in name.lower()).strip("-")
        product = Product(
            name=name, brand=brand, category=category, retailer=retailer,
            url=f"https://example.com/sample/{slug}", condition=condition,
            quantity_text=qty, quantity_amount=parsed.amount if parsed else None,
            quantity_unit=parsed.unit if parsed else None, source=SOURCE_SAMPLE,
            notes="Demonstration data. These prices are made up and are not real.",
            created_at=now - timedelta(days=history[0][0]))
        ctx.products.save(product)
        for days_ago, price, ref, ship, coupon, stock in history:
            ctx.products.add_observation(PriceObservation(
                product_id=product.id, price=price, reference_price=ref, shipping=ship,
                coupon=coupon, in_stock=stock, source=SOURCE_SAMPLE,
                observed_at=now - timedelta(days=days_ago)))
        added += 1
    return added


def remove_sample_data(ctx: AppContext) -> int:
    return ctx.products.delete_by_source(SOURCE_SAMPLE)

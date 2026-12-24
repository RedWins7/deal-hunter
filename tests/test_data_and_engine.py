import sqlite3

import pytest

from dealhunter.core.models import PriceObservation, Product, SearchProfile
from dealhunter.data.database import migrate
from dealhunter.services import starter_data
from dealhunter.services.app_context import AppContext
from dealhunter.services.deal_engine import (VIEW_ACTIVE, VIEW_ALL, QuickFilters, apply_quick_filters,
                                             deals_for_view)


@pytest.fixture
def ctx():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    migrate(conn)
    return AppContext(conn)


def test_profile_crud(ctx):
    p = ctx.profiles.save(SearchProfile(name="Tools", keywords=["drill"], min_discount_pct=25))
    assert ctx.profiles.get(p.id).keywords == ["drill"]
    copy = ctx.profiles.duplicate(p.id)
    assert copy.name == "Tools (copy)" and copy.id != p.id
    ctx.profiles.set_active(p.id, False)
    assert ctx.profiles.get(p.id).active is False
    ctx.profiles.delete(p.id)
    assert ctx.profiles.get(p.id) is None


def test_product_and_history(ctx):
    prod = ctx.products.save(Product(name="Drill", category="Tools", retailer="Shop",
                                     quantity_amount=1, quantity_unit="item"))
    ctx.products.add_observation(PriceObservation(product_id=prod.id, price=50, in_stock=None))
    obs = ctx.products.observations(prod.id)
    assert len(obs) == 1 and obs[0].in_stock is None
    ctx.products.delete(prod.id)
    assert ctx.products.observations(prod.id) == []     # history deleted with product


def test_settings(ctx):
    assert ctx.settings.get("currency") == "$"
    ctx.settings.set("currency", "€")
    assert ctx.currency == "€"


def test_sample_data_is_labelled_and_removable(ctx):
    starter_data.add_example_profiles(ctx)
    added = starter_data.add_sample_data(ctx)
    assert added > 5
    products = ctx.products.list()
    assert all(p.is_sample and p.name.startswith("[SAMPLE]") for p in products)
    assert all("example.com" in p.url for p in products)
    assert starter_data.remove_sample_data(ctx) == added
    assert ctx.products.list() == []


def test_profiles_filter_deals(ctx):
    starter_data.add_example_profiles(ctx)
    starter_data.add_sample_data(ctx)
    cat_profile = next(p for p in ctx.profiles.list() if p.name == "Cat Food")
    deals = ctx.evaluate_deals()
    matched = [d for d in deals if cat_profile.id in d.matching_profiles]
    assert matched, "the half-price sample cat food should match"
    for d in matched:
        assert d.unit_price_in(ctx.catalog, "lb") <= 0.60
        assert d.discount_for("verified") >= 50


def test_ninety_percent_filter(ctx):
    starter_data.add_sample_data(ctx)
    deals = apply_quick_filters(ctx.evaluate_deals(), QuickFilters(min_discount=90, discount_basis="claimed"))
    assert deals and all(d.claimed_discount >= 90 for d in deals)


def test_price_only_filter(ctx):
    starter_data.add_sample_data(ctx)
    deals = apply_quick_filters(ctx.evaluate_deals(), QuickFilters(max_price=10))
    assert deals and all(d.total_price <= 10 for d in deals)


def test_retailer_registry(ctx):
    assert any(c.id == "manual" for c in ctx.connectors)
    assert ctx.connector_errors == []


def test_turning_a_profile_off_hides_its_deals(ctx):
    starter_data.add_example_profiles(ctx)
    starter_data.add_sample_data(ctx)
    profiles = ctx.profiles.list()
    cat = next(p for p in profiles if p.name == "Cat Food")
    before = deals_for_view(ctx.evaluate_deals(), profiles, VIEW_ACTIVE)
    assert any(cat.id in d.matching_profiles for d in before.deals)

    ctx.profiles.set_active(cat.id, False)
    ctx.invalidate()
    profiles = ctx.profiles.list()
    after = deals_for_view(ctx.evaluate_deals(), profiles, VIEW_ACTIVE)
    others_active = {p.id for p in profiles if p.active}
    for d in after.deals:
        assert others_active & set(d.matching_profiles), "only deals of ACTIVE profiles may show"
    assert len(after.deals) < len(before.deals)
    assert after.hidden == len(ctx.evaluate_deals()) - len(after.deals)


def test_all_profiles_off_shows_nothing_but_all_view_shows_everything(ctx):
    starter_data.add_example_profiles(ctx)
    starter_data.add_sample_data(ctx)
    for p in ctx.profiles.list():
        ctx.profiles.set_active(p.id, False)
    ctx.invalidate()
    deals, profiles = ctx.evaluate_deals(), ctx.profiles.list()
    off = deals_for_view(deals, profiles, VIEW_ACTIVE)
    assert off.deals == [] and off.reason == "all_off"
    assert len(deals_for_view(deals, profiles, VIEW_ALL).deals) == len(deals)


def test_no_profiles_shows_everything(ctx):
    starter_data.add_sample_data(ctx)
    view = deals_for_view(ctx.evaluate_deals(), [], VIEW_ACTIVE)
    assert len(view.deals) == len(ctx.evaluate_deals()) and view.reason == "no_profiles"


def test_profile_report_explains_near_misses(ctx):
    from dealhunter.services.deal_engine import profile_report
    starter_data.add_example_profiles(ctx)
    starter_data.add_sample_data(ctx)
    deals = ctx.evaluate_deals()
    electronics = next(p for p in ctx.profiles.list() if p.name == "Electronics")
    report = profile_report(electronics, deals, ctx.catalog)
    assert report.deals == sum(1 for d in deals if electronics.id in d.matching_profiles)
    assert report.near_misses >= 1                 # sample electronics exist but miss 40%+ off
    assert report.main_reason == "not 40%+ off"
    view = deals_for_view(deals, ctx.profiles.list(), VIEW_ACTIVE)
    assert 0 < view.near_misses <= view.hidden

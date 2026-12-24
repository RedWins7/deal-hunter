from pathlib import Path

import pytest

from dealhunter.core.models import SearchProfile
from dealhunter.retailers import http
from dealhunter.retailers.base import RetailerConnector, RetailerError, RetailerOffer
from dealhunter.retailers.slickdeals import parse_feed
from dealhunter.services import searcher, store_links
from dealhunter.services.app_context import AppContext
from dealhunter.data.database import connect


FIXTURE = Path(__file__).parent / "fixtures" / "slickdeals_sample.xml"


@pytest.fixture
def ctx(tmp_path):
    return AppContext(connect(tmp_path / "t.db"))


def test_queries_from_active_profiles_only():
    ps = [SearchProfile("Cat", keywords=["cat food", "Friskies"]),
          SearchProfile("Off", active=False, keywords=["tv"]),
          SearchProfile("Paper towels"),
          SearchProfile("Dup", keywords=["CAT FOOD"])]
    assert searcher.queries_for(ps) == ["cat food", "Friskies", "Paper towels"]


class FakeShop(RetailerConnector):
    id, name, source_label = "fake", "Fake shop", ""
    min_seconds_between_requests = 0

    def __init__(self, price=10.0, fail=False):
        super().__init__()
        self.price, self.fail = price, fail

    def search(self, query, max_results=25):
        if self.fail:
            raise RetailerError("the site refused the request (403)")
        return [RetailerOffer(f"{query} 5 lb", self.price, "https://x.test/1", "Fake", 20.0,
                              retailer_product_id="1")]


def test_search_saves_then_updates_not_duplicates(ctx):
    shop = FakeShop()
    ctx.connectors = [shop]
    report = searcher.save_results(ctx, searcher.run_searches([shop], ["cat food"]))
    assert (report.new_products, report.updated_prices) == (1, 1)
    p = ctx.products.list()[0]
    assert p.source == "api:fake" and p.quantity_amount == 5
    again = searcher.save_results(ctx, searcher.run_searches([shop], ["cat food"]))
    assert (again.new_products, again.updated_prices) == (0, 0)     # same price: nothing new
    shop.price = 8.0
    third = searcher.save_results(ctx, searcher.run_searches([shop], ["cat food"]))
    assert (third.new_products, third.updated_prices) == (0, 1)
    assert len(ctx.products.observations(p.id)) == 2


def test_refused_store_is_reported_and_not_retried():
    shop = FakeShop(fail=True)
    results = searcher.run_searches([shop], ["a", "b", "c"])
    assert results[0].searched == 1 and "refused" in results[0].errors[0]


def test_robots_txt_is_respected(monkeypatch):
    http._ROBOTS.clear()
    monkeypatch.setattr(http, "_fetch", lambda url, t: b"User-agent: *\nDisallow: /search\n")
    assert not http.allowed_by_robots("https://shop.test/search?q=x")
    assert http.allowed_by_robots("https://shop.test/feed?q=x")
    with pytest.raises(RetailerError, match="doesn't allow"):
        http.get("https://shop.test/search?q=x")


def test_browser_links(ctx):
    target = next(s for s in store_links.STORES if s.id == "target")
    assert target.url("cat food") == "https://www.target.com/s?searchTerm=cat+food"
    assert [s.id for s in store_links.chosen(ctx.settings)] == [
        s.id for s in store_links.STORES if s.id in store_links.DEFAULT_ON]
    ctx.settings.set("browser_stores", ["chewy"])
    assert [s.id for s in store_links.chosen(ctx.settings)] == ["chewy"]


def test_slickdeals_feed_parsing():
    offers = parse_feed(FIXTURE.read_bytes())
    assert len(offers) == 3                       # the item with no price is skipped, not guessed
    a, b, c = offers
    assert (a.price, a.reference_price, a.retailer) == (21.0, None, "Sam's Club")
    assert a.url == "https://slickdeals.net/f/1000001-example"          # tracking tags removed
    assert a.retailer_product_id == "thread-1000001" and a.image_url.startswith("https://")
    assert (b.price, b.reference_price, b.retailer, b.shipping) == (14.49, 21.99, "Amazon", 0.0)
    assert (c.price, c.retailer) == (15.0, "Target")


def test_bad_feed_is_an_error_not_a_crash():
    with pytest.raises(RetailerError):
        parse_feed(b"<html>blocked</html")


def test_unknown_discount_is_a_profile_choice(ctx):
    from dealhunter.core.models import PriceObservation, Product
    from dealhunter.services.deal_engine import why_not_a_deal
    p = ctx.products.save(Product("Example cat food 32 lb", retailer="Amazon", source="feed:slickdeals"))
    ctx.products.add_observation(PriceObservation(p.id, 21.0, source="feed:slickdeals"))
    deal = next(d for d in ctx.evaluate_deals() if d.product.id == p.id)
    prof = SearchProfile("Cat", keywords=["cat food"], min_discount_pct=50)
    assert why_not_a_deal(prof, deal, ctx.catalog) is None              # shown by default, as "unknown"
    prof.include_unknown_discount = False
    assert why_not_a_deal(prof, deal, ctx.catalog) == "not 50%+ off"


def test_slickdeals_titles_are_cleaned():
    from dealhunter.retailers.slickdeals import clean_title
    assert clean_title("$12.88 SAMS CLUB ZEISS Lens Wipes, 250 ct", "Sam's Club", "sams-club") == "ZEISS Lens Wipes, 250 ct"
    assert clean_title("$139.99* | 27\" Samsung Odyssey G5", "Amazon") == "27\" Samsung Odyssey G5"
    assert clean_title("$7.19 S&S CLIP Q Purina Friskies Lil Lickables", "Amazon") == "Purina Friskies Lil Lickables"
    assert clean_title("$94.99: Samsung 27\" Monitor", "Amazon") == "Samsung 27\" Monitor"
    assert clean_title("3-Lb Nutrish Dry Cat Food $2.55 w/ Clip Coupons", "Amazon") == "3-Lb Nutrish Dry Cat Food $2.55 w/ Clip Coupons"


def test_loads_do_not_multiply_the_size():
    from dealhunter.core.quantity_parser import parse_quantity
    q = parse_quantity("118-Oz Liquid Laundry Detergent (94 Loads)")
    assert (q.amount, q.unit) == (118, "oz")
    q = parse_quantity("5.5 oz cans, 24 count")
    assert (q.amount, q.unit) == (132, "oz")


def test_deal_page_fills_in_expiry_and_list_price():
    from dealhunter.retailers.slickdeals import apply_deal_page
    page = ('<meta class="swiftype" name="dealScore" data-type="integer" content="21">'
            '<meta class="swiftype" name="expired" data-type="enum" content="yes">'
            '<meta class="swiftype" name="brand" data-type="string" content="Purina">'
            '<meta class="swiftype" name="published_at" data-type="date" content="2026-10-30T03:56:05-07:00">'
            '{"finalPrice":"7.99","listPrice":"15.99"} {"finalPrice":919,"listPrice":920}')
    o = apply_deal_page(RetailerOffer("Friskies 16 lb", 7.99, "https://slickdeals.net/f/1", "Woot"), page)
    assert o.expired and o.reference_price == 15.99 and o.price == 7.99
    assert o.votes == 21 and o.brand == "Purina" and o.posted_at.month == 10


class DetailShop(FakeShop):
    has_details = True

    def search(self, query, max_results=25):
        return [RetailerOffer("cat food A", 5.0, "https://x.test/a", "S", retailer_product_id="a"),
                RetailerOffer("cat food B", 6.0, "https://x.test/b", "S", retailer_product_id="b")]

    def details(self, offer):
        offer.expired = offer.retailer_product_id == "b"
        offer.reference_price = 10.0
        return offer


def test_ended_deals_are_dropped_and_removed(ctx):
    shop = DetailShop()
    ctx.connectors = [shop]
    prof = [SearchProfile("Cat", keywords=["cat food"])]
    first = searcher.save_results(ctx, searcher.run_searches([shop], ["cat food"], profiles=prof))
    assert first.new_products == 1                                       # B had ended: not added
    assert ctx.products.list()[0].name == "cat food A"
    assert ctx.products.observations(ctx.products.list()[0].id)[-1].reference_price == 10.0
    shop.details = lambda o: (setattr(o, "expired", True), o)[1]          # now A has ended too
    second = searcher.save_results(ctx, searcher.run_searches([shop], ["cat food"], profiles=prof))
    assert second.removed_ended == 1 and ctx.products.list() == []


def test_model_numbers_are_not_sizes():
    from dealhunter.core.quantity_parser import parse_quantity
    assert parse_quantity('27" Samsung Odyssey G8 G80HF 5K Monitor') is None
    assert str(parse_quantity("Friskies 24x5.5oz")) == "132 oz"
    assert parse_quantity("LG 27 inch Gaming Monitor, 27G41WB") is None
    assert str(parse_quantity("Cat Food 3.15lb bag")) == "3.15 lb"

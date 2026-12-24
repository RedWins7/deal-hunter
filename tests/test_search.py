import pytest

from dealhunter.core.models import SearchProfile
from dealhunter.retailers import http
from dealhunter.retailers.base import RetailerConnector, RetailerError, RetailerOffer
from dealhunter.services import searcher, store_links
from dealhunter.services.app_context import AppContext
from dealhunter.data.database import connect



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

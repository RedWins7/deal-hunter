from datetime import datetime, timedelta, timezone

import pytest

from dealhunter.core.pricing import (PricePoint, check_reference_price, compute_stats,
                                     discount_pct, effective_price, verified_discount_pct)
from dealhunter.core.scoring import score_deal

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


def history(*pairs):
    return [PricePoint(NOW - timedelta(days=d), p) for d, p in pairs]


def test_discount():
    assert discount_pct(6.19, 29.99) == pytest.approx(79.36, abs=0.01)
    assert discount_pct(10, 10) == 0
    assert discount_pct(12, 10) == 0
    assert discount_pct(10, None) is None


def test_effective_price():
    assert effective_price(10, 5, 3) == 12
    assert effective_price(2, 0, 5) == 0


def test_stats():
    s = compute_stats(history((30, 20), (20, 22), (10, 21), (0, 10)))
    assert s.current == 10 and s.previous == 21 and s.lowest == 10 and s.highest == 22
    assert s.prior_median == 21
    assert s.history_level == "limited"            # only 3 earlier checks
    assert verified_discount_pct(10, s) == pytest.approx(52.38, abs=0.01)


def test_inflated_reference_is_flagged():
    s = compute_stats(history((40, 25), (30, 24), (20, 25), (0, 20)))
    check = check_reference_price(20, 60, s, NOW)
    assert check.inflated
    assert "higher than any price" in check.warnings[0]


def test_price_raised_before_sale_is_flagged():
    s = compute_stats(history((60, 100), (45, 100), (30, 100), (5, 150), (0, 90)))
    check = check_reference_price(90, 150, s, NOW)
    assert check.inflated
    assert any("raised" in w for w in check.warnings)


def test_honest_reference_not_flagged():
    s = compute_stats(history((40, 30), (30, 30), (20, 30), (0, 15)))
    assert not check_reference_price(15, 30, s, NOW).inflated


def _score(stats, price, ref, **kw):
    check = check_reference_price(price, ref, stats, NOW)
    return score_deal(price, ref, kw.get("shipping", 0), kw.get("coupon", 0), kw.get("in_stock", True),
                      stats, check)


def test_genuine_low_beats_inflated_discount():
    genuine = compute_stats(history((50, 30), (40, 30), (30, 29), (20, 30), (0, 15)))
    inflated = compute_stats(history((50, 30), (40, 30), (30, 29), (20, 30), (0, 28)))
    good = _score(genuine, 15, 30)       # really half price
    fake = _score(inflated, 28, 100)     # claims 72% off, but normal price
    assert good.score > fake.score + 30


def test_no_history_is_capped():
    s = compute_stats(history((0, 1)))
    result = _score(s, 1, 100)
    assert result.score <= 75
    assert result.history_level == "none"


def test_out_of_stock_is_capped():
    s = compute_stats(history((50, 30), (40, 30), (30, 29), (20, 30), (0, 10)))
    assert _score(s, 10, 30, in_stock=False).score <= 40


def test_score_range():
    s = compute_stats(history((50, 30), (40, 30), (30, 29), (20, 30), (0, 3)))
    r = _score(s, 3, 30)
    assert 0 <= r.score <= 100 and r.rating in ("Exceptional", "Great")

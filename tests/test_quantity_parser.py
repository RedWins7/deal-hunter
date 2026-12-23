import pytest

from dealhunter.core.quantity_parser import parse_quantity
from dealhunter.core.units import UnitCatalog


@pytest.mark.parametrize("text, amount, unit", [
    ("Friskies Dry Cat Food 3.15 lb bag", 3.15, "lb"),
    ("Wet Food 24 x 5.5 oz", 132, "oz"),
    ("Wet Food 5.5 oz x 24", 132, "oz"),
    ("Fancy Feast 3 oz cans, 24 count", 72, "oz"),
    ("Sparkling Water 12 pack 12 fl oz", 144, "fl oz"),
    ("Paper Towels, 6 Rolls", 6, "roll"),
    ("Samsung 2TB SSD", 2, "TB"),
    ("Detergent 1.5 L", 1.5, "l"),
    ("Coffee 1,000 g", 1000, "g"),
    ("Batteries pack of 24", 24, "item"),
    ("Dish pods, 90 count", 90, "item"),
])
def test_parses(text, amount, unit):
    result = parse_quantity(text)
    assert result is not None, text
    assert result.unit == unit
    assert result.amount == pytest.approx(amount)


def test_fl_oz_is_not_weight():
    assert parse_quantity("Juice 64 fl oz").unit == "fl oz"


def test_dollar_amounts_are_ignored():
    assert parse_quantity("Only $5.99 each") is None


def test_nothing_found():
    assert parse_quantity("27-inch gaming monitor") is None
    assert parse_quantity("") is None


def test_several_sizes_lowers_confidence():
    result = parse_quantity("Laptop 16GB RAM 512GB SSD")
    assert result.confidence == "low"


def test_custom_unit_is_recognised():
    cat = UnitCatalog.default()
    cat.add_custom("scoop")
    assert parse_quantity("Protein powder 30 scoops", cat).unit == "scoop"
    assert parse_quantity("Protein powder 30 scoop", cat).amount == 30

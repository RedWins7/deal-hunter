import pytest

from dealhunter.core.units import UnitCatalog, format_unit_price


@pytest.fixture
def cat():
    return UnitCatalog.default()


def test_weight_conversion(cat):
    assert cat.convert(1, "lb", "oz") == pytest.approx(16)
    assert cat.convert(1, "kg", "lb") == pytest.approx(2.20462, rel=1e-4)


def test_aliases(cat):
    assert cat.get("Pounds").key == "lb"
    assert cat.get("fl. oz").key == "fl oz"
    assert cat.get("Cans").key == "can"


def test_cannot_compare_different_families(cat):
    assert cat.convert(1, "lb", "gallon") is None
    assert cat.convert(1, "can", "roll") is None
    assert cat.unit_price(10, 2, "can", "lb") is None


def test_unit_price(cat):
    value, unit = cat.unit_price(6.19, 22, "lb")
    assert unit.key == "lb" and value == pytest.approx(0.2814, rel=1e-3)
    value, unit = cat.unit_price(80, 2, "TB", "GB")
    assert unit.key == "GB" and value == pytest.approx(0.04)


def test_unit_price_needs_a_size(cat):
    assert cat.unit_price(10, None, None) is None
    assert cat.unit_price(10, 0, "lb") is None


def test_custom_units(cat):
    cat.add_custom("scoop")
    assert cat.unit_price(5, 10, "scoop")[0] == pytest.approx(0.5)
    cat.add_custom("stick", per_unit="oz", factor=4)
    assert cat.convert(4, "stick", "lb") == pytest.approx(1)
    with pytest.raises(ValueError):
        cat.add_custom("lb")


def test_format():
    assert format_unit_price(0.2814, "lb") == "$0.28/lb"
    assert format_unit_price(0.0123, "sheet") == "$0.012/sheet"
    assert format_unit_price(None, "lb") == "n/a"

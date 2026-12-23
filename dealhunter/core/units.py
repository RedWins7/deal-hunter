"""
Universal units of measure.

Every unit belongs to a "family". Units can only be converted (and prices
only compared) inside the same family:

    mass      g, kg, oz, lb ...          -> price per lb, per kg ...
    volume    ml, l, fl oz, gallon ...   -> price per gallon, per liter ...
    data      MB, GB, TB                 -> price per GB, per TB
    count:*   item, can, roll, load ...  -> price per can, per roll ...

Each kind of "count" (cans, rolls, loads, pods ...) is its own family, because
a price per can can't be compared with a price per roll.

Users can add custom units in Settings. A custom unit either joins an existing
family (for example "stick = 4 oz") or starts its own new family.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Unit:
    key: str                 # the name shown to the user, e.g. "lb"
    family: str              # e.g. "mass"
    factor: float            # how many base units are in ONE of this unit
    aliases: tuple[str, ...] = ()   # other ways of writing it, e.g. "lbs", "pound"
    custom: bool = False


FAMILY_LABELS = {
    "mass": "Weight",
    "volume": "Volume",
    "data": "Data storage",
}

# Base units: mass = gram, volume = milliliter, data = gigabyte, count = 1 item.
_BUILT_IN_UNITS: list[Unit] = [
    # --- Weight ---
    Unit("mg", "mass", 0.001, ("milligram", "milligrams")),
    Unit("g", "mass", 1.0, ("gram", "grams", "gr")),
    Unit("kg", "mass", 1000.0, ("kilogram", "kilograms", "kgs", "kilo", "kilos")),
    Unit("oz", "mass", 28.349523125, ("ounce", "ounces", "oz.")),
    Unit("lb", "mass", 453.59237, ("lbs", "pound", "pounds", "lb.", "lbs.")),
    # --- Volume ---
    Unit("ml", "volume", 1.0, ("milliliter", "milliliters", "millilitre", "millilitres", "mL")),
    Unit("l", "volume", 1000.0, ("liter", "liters", "litre", "litres", "ltr")),
    Unit("fl oz", "volume", 29.5735295625, ("fl. oz", "fl. oz.", "fl.oz", "fl.oz.", "floz",
                                            "fluid ounce", "fluid ounces")),
    Unit("pint", "volume", 473.176473, ("pints", "pt")),
    Unit("quart", "volume", 946.352946, ("quarts", "qt")),
    Unit("gallon", "volume", 3785.411784, ("gallons", "gal")),
    # --- Data storage (decimal, the way drive makers count) ---
    Unit("MB", "data", 0.001, ("megabyte", "megabytes")),
    Unit("GB", "data", 1.0, ("gigabyte", "gigabytes")),
    Unit("TB", "data", 1000.0, ("terabyte", "terabytes")),
    # --- Counts (each its own family) ---
    Unit("item", "count:item", 1.0, ("items", "count", "ct", "ct.", "each", "ea",
                                     "pc", "pcs", "piece", "pieces", "unit", "units")),
    Unit("can", "count:can", 1.0, ("cans",)),
    Unit("pouch", "count:pouch", 1.0, ("pouches",)),
    Unit("roll", "count:roll", 1.0, ("rolls",)),
    Unit("sheet", "count:sheet", 1.0, ("sheets",)),
    Unit("load", "count:load", 1.0, ("loads",)),
    Unit("pod", "count:pod", 1.0, ("pods",)),
    Unit("tablet", "count:tablet", 1.0, ("tablets", "tabs")),
    Unit("capsule", "count:capsule", 1.0, ("capsules", "caps")),
    Unit("bottle", "count:bottle", 1.0, ("bottles",)),
    Unit("pair", "count:pair", 1.0, ("pairs",)),
    Unit("diaper", "count:diaper", 1.0, ("diapers",)),
    Unit("wipe", "count:wipe", 1.0, ("wipes",)),
    Unit("bag", "count:bag", 1.0, ("bags",)),
]

# Unit shown by default for each family (can be changed in Settings).
DEFAULT_DISPLAY_UNITS = {"mass": "lb", "volume": "fl oz", "data": "TB"}


def family_label(family: str) -> str:
    """A friendly name for a family, e.g. 'count:can' -> 'Count (cans)'."""
    if family in FAMILY_LABELS:
        return FAMILY_LABELS[family]
    if family.startswith("count:"):
        return f"Count ({family.split(':', 1)[1]}s)"
    if family.startswith("custom:"):
        return f"Custom ({family.split(':', 1)[1]})"
    return family


@dataclass
class UnitCatalog:
    """All known units (built-in + custom) and the conversions between them."""

    units: dict[str, Unit] = field(default_factory=dict)
    display_units: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_DISPLAY_UNITS))

    @classmethod
    def default(cls) -> "UnitCatalog":
        catalog = cls()
        for unit in _BUILT_IN_UNITS:
            catalog.units[unit.key] = unit
        return catalog

    # ---------- looking units up ----------
    def get(self, name: str | None) -> Unit | None:
        """Find a unit by its name or any alias (not case-sensitive, except MB/GB/TB vs mb)."""
        if not name:
            return None
        name = name.strip()
        if name in self.units:
            return self.units[name]
        lowered = name.lower()
        for unit in self.units.values():
            if unit.key.lower() == lowered or lowered in (a.lower() for a in unit.aliases):
                return unit
        return None

    def all_spellings(self) -> dict[str, Unit]:
        """Every way of writing every unit -> the unit. Used by the quantity parser."""
        spellings: dict[str, Unit] = {}
        for unit in self.units.values():
            for spelling in (unit.key, *unit.aliases):
                spellings[spelling.lower()] = unit
        return spellings

    def families(self) -> list[str]:
        seen: list[str] = []
        for unit in self.units.values():
            if unit.family not in seen:
                seen.append(unit.family)
        return seen

    def units_in_family(self, family: str) -> list[Unit]:
        return [u for u in self.units.values() if u.family == family]

    def display_unit_for(self, family: str) -> Unit | None:
        """The unit used to show prices for this family (e.g. per lb for weights)."""
        key = self.display_units.get(family)
        if key and key in self.units and self.units[key].family == family:
            return self.units[key]
        members = self.units_in_family(family)
        # For counts and custom families there is normally only one unit.
        return members[0] if members else None

    # ---------- custom units ----------
    def add_custom(self, name: str, family: str | None = None, factor: float = 1.0,
                   per_unit: str | None = None) -> Unit:
        """
        Add a user-defined unit.

        - add_custom("scoop")                     -> a new family of its own
        - add_custom("stick", per_unit="oz", factor=4)  -> 1 stick = 4 oz (joins Weight)
        """
        name = name.strip()
        if not name:
            raise ValueError("A custom unit needs a name.")
        if self.get(name) is not None:
            raise ValueError(f"A unit called '{name}' already exists.")
        plural = () if name.lower().endswith("s") else (name + "s",)
        if per_unit:
            base = self.get(per_unit)
            if base is None:
                raise ValueError(f"Unknown unit '{per_unit}'.")
            if factor <= 0:
                raise ValueError("The amount must be greater than zero.")
            unit = Unit(name, base.family, base.factor * factor, plural, custom=True)
        else:
            unit = Unit(name, family or f"custom:{name}", 1.0, plural, custom=True)
        self.units[unit.key] = unit
        return unit

    def remove_custom(self, name: str) -> None:
        unit = self.units.get(name)
        if unit and unit.custom:
            del self.units[name]

    def custom_units(self) -> list[Unit]:
        return [u for u in self.units.values() if u.custom]

    # ---------- conversions ----------
    def convert(self, amount: float, from_unit: str, to_unit: str) -> float | None:
        """Convert an amount, or return None if the units can't be compared."""
        src, dst = self.get(from_unit), self.get(to_unit)
        if src is None or dst is None or src.family != dst.family:
            return None
        return amount * src.factor / dst.factor

    def unit_price(self, price: float | None, amount: float | None, unit: str | None,
                   target_unit: str | None = None) -> tuple[float, Unit] | None:
        """
        Price per one target unit, e.g. $6.19 for 22 lb -> ($0.28, lb).

        If target_unit is not given, the family's display unit is used.
        Returns None when there's no meaningful answer (no size, wrong family...).
        """
        if price is None or not amount or amount <= 0 or not unit:
            return None
        src = self.get(unit)
        if src is None:
            return None
        dst = self.get(target_unit) if target_unit else self.display_unit_for(src.family)
        if dst is None or dst.family != src.family:
            return None
        amount_in_target = self.convert(amount, src.key, dst.key)
        if not amount_in_target:
            return None
        return price / amount_in_target, dst


def format_unit_price(value: float | None, unit: Unit | str | None, currency: str = "$") -> str:
    """$0.2814 per lb -> '$0.28/lb'; tiny prices keep more decimals ('$0.004/sheet')."""
    if value is None or unit is None:
        return "n/a"
    name = unit.key if isinstance(unit, Unit) else unit
    if value >= 0.10:
        text = f"{value:,.2f}"
    elif value >= 0.01:
        text = f"{value:.3f}"
    else:
        text = f"{value:.4f}"
    return f"{currency}{text}/{name}"

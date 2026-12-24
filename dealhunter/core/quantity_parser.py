"""
Reads package sizes out of product titles.

Examples it understands:
    "Cat Food 3.15 lb bag"             -> 3.15 lb
    "Wet Food 24 x 5.5 oz"             -> 132 oz
    "5.5 oz cans, 24 count"            -> 132 oz
    "Sparkling Water 12 pack 12 fl oz" -> 144 fl oz
    "Paper Towels, 6 Rolls"            -> 6 roll
    "2TB SSD"                          -> 2 TB

The result always says how sure it is ("high", "medium", "low"), and the user
can always correct it in the product form. If nothing is found, we return None
instead of guessing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .units import UnitCatalog

_NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+"
_PACK_PATTERNS = [
    r"pack\s+of\s+(\d+)",
    r"case\s+of\s+(\d+)",
    r"box\s+of\s+(\d+)",
    r"set\s+of\s+(\d+)",
    r"(\d+)\s*-?\s*(?:pack|packs|pk|pk\.|ct\s+pack)\b",
]
# Counts that describe what's IN one package ("94 loads", "200 sheets"), not how many packages:
# they never multiply a weight or volume.
_CONTENT_COUNTS = {"load", "sheet", "tablet", "capsule", "wipe", "pod", "diaper"}


@dataclass
class ParsedQuantity:
    amount: float
    unit: str
    confidence: str        # "high", "medium" or "low"
    explanation: str

    def __str__(self) -> str:
        amount = f"{self.amount:g}"
        return f"{amount} {self.unit}"


def _to_float(text: str) -> float:
    return float(text.replace(",", ""))


def _build_unit_regex(catalog: UnitCatalog) -> tuple[str, dict]:
    spellings = catalog.all_spellings()
    # Longest first, so "fl oz" wins over "oz", and "lbs" over "lb".
    names = sorted(spellings, key=len, reverse=True)
    alternation = "|".join(re.escape(n) for n in names)
    return rf"(?<![a-z])(?:{alternation})(?![a-z0-9])", spellings


def parse_quantity(text: str, catalog: UnitCatalog | None = None) -> ParsedQuantity | None:
    """Find the total package size in a piece of text, or None if there isn't one."""
    if not text:
        return None
    catalog = catalog or UnitCatalog.default()
    unit_re, spellings = _build_unit_regex(catalog)
    lowered = text.lower().replace("×", "x")

    def unit_of(match_text: str):
        return spellings.get(match_text.lower().strip())

    # 1) "24 x 5.5 oz"  or  "5.5 oz x 24"
    multi = re.search(rf"(?<![\w.,$])(\d+)\s*x\s*({_NUMBER})\s*-?\s*({unit_re})", lowered)
    if multi:
        count, amount, unit = int(multi.group(1)), _to_float(multi.group(2)), unit_of(multi.group(3))
        if unit and count > 0:
            return ParsedQuantity(count * amount, unit.key, "high",
                                  f"Found '{multi.group(0).strip()}' = {count} × {amount:g} {unit.key}")
    multi_rev = re.search(rf"(?<![\w.,$])({_NUMBER})\s*-?\s*({unit_re})\s*x\s*(\d+)(?![\d.])", lowered)
    if multi_rev:
        amount, unit, count = _to_float(multi_rev.group(1)), unit_of(multi_rev.group(2)), int(multi_rev.group(3))
        if unit and count > 0:
            return ParsedQuantity(count * amount, unit.key, "high",
                                  f"Found '{multi_rev.group(0).strip()}' = {count} × {amount:g} {unit.key}")

    # 2) Every "number + unit" in the text
    measures = []
    for m in re.finditer(rf"(?<![\w.,$])({_NUMBER})\s*-?\s*({unit_re})", lowered):
        unit = unit_of(m.group(2))
        if unit:
            measures.append((_to_float(m.group(1)), unit, m.group(0).strip()))
    physical = [m for m in measures if not m[1].family.startswith("count:")]
    counts = [m for m in measures if m[1].family.startswith("count:")]

    # 3) Pack multipliers like "12 pack", "pack of 6"
    pack = None
    for pattern in _PACK_PATTERNS:
        p = re.search(pattern, lowered)
        if p:
            pack = (int(p.group(1)), p.group(0).strip())
            break

    if physical:
        amount, unit, found = physical[0]
        different = {(round(a, 6), u.key) for a, u, _ in physical}
        confidence = "high" if len(different) == 1 else "low"
        note = f"Found '{found}'"
        if len(different) > 1:
            note += " (the text mentions several sizes, so please check this)"
        multiplier = None
        if pack and pack[0] > 1:
            multiplier = pack
        elif (package_counts := [c for c in counts if c[1].key not in _CONTENT_COUNTS]) \
                and package_counts[0][0] > 1:
            multiplier = (int(package_counts[0][0]), package_counts[0][2])
        if multiplier:
            total = amount * multiplier[0]
            return ParsedQuantity(total, unit.key, "medium" if confidence == "high" else "low",
                                  f"{note} × '{multiplier[1]}' = {total:g} {unit.key} in total")
        return ParsedQuantity(amount, unit.key, confidence, note)

    if counts:
        amount, unit, found = counts[0]
        confidence = "high" if len(counts) == 1 else "medium"
        note = f"Found '{found}'"
        if len(counts) > 1:
            note += " (other counts are mentioned too, so please check this)"
        return ParsedQuantity(amount, unit.key, confidence, note)

    if pack and pack[0] > 0:
        return ParsedQuantity(float(pack[0]), "item", "medium", f"Found '{pack[1]}'")

    return None

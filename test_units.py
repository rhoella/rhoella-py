"""Units parity (rhoella#40): the pure-Python CLDR reader's unit
surfaces must match the Ruby reference exactly across the oracle cases
(fixtures/units-oracle.json) — display names in three forms, pluralized
patterns per count, and the compound patterns, over every baked locale.
Missing units are loud, never an English fallback.

Run from the repository root:  python3 test_units.py
"""
import json
from pathlib import Path

from rhoella import (
    CldrError,
    set_cldr_data,
    unit_compound_pattern,
    unit_name,
    unit_pattern,
)

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "units-oracle.json").read_text())

names = 0
for unit, locale, form, want in oracle["cases"]["names"]:
    got = unit_name(unit, locale, form)
    assert got == want, f"unit_name({unit!r}, {locale}, {form})"
    names += 1

patterns = 0
for unit, count, locale, form, want in oracle["cases"]["patterns"]:
    got = unit_pattern(unit, count, locale, form)
    assert got == want, f"unit_pattern({unit!r}, {count}, {locale}, {form})"
    patterns += 1

compounds = 0
for kind, locale, form, want in oracle["cases"]["compounds"]:
    got = unit_compound_pattern(kind, locale, form)
    assert got == want, f"unit_compound_pattern({kind!r}, {locale}, {form})"
    compounds += 1

assert names >= 8000, f"names coverage collapsed: {names}"
assert patterns >= 6000, f"patterns coverage collapsed: {patterns}"
assert compounds >= 1000, f"compounds coverage collapsed: {compounds}"

try:
    unit_name("length-nonesuch", "en")
    raise AssertionError("missing unit must raise CldrError")
except CldrError as error:
    assert "carries no unit 'length-nonesuch'" in str(error), error

try:
    unit_compound_pattern("perUnit", "en")
    raise AssertionError("missing compound kind must raise CldrError")
except CldrError as error:
    assert "no compound unit pattern 'perUnit'" in str(error), error

try:
    unit_name("length-kilometer", "en", "wide")
    raise AssertionError("unknown form must raise CldrError")
except CldrError as error:
    assert "unknown unit form" in str(error), error

assert unit_name("length-kilometer", "xx-YY") is None
assert unit_pattern("length-kilometer", 2, "xx-YY") is None
assert unit_compound_pattern("per", "xx-YY") is None

# CLDR 49's de draft carries patterns but no display name.
try:
    unit_name("duration-day-person", "de")
    raise AssertionError("missing display name must raise CldrError")
except CldrError as error:
    assert "no display name" in str(error), error
assert unit_pattern("duration-day-person", 2, "de") == "{0} Tage"

print(
    f"python units: {names} names, {patterns} patterns, "
    f"{compounds} compounds match the reference")

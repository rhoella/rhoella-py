"""The unit preferences parity (rhoella/rhoella#202): the host surface's
unit_preferences and unit_preference must match the Ruby reference
exactly across the oracle cases (3,972 rows) — the resolved territory
records, the 96-locale × 41-pair grid, the TR35 usage truncation, the
ladder and the unknown-locale None.

Run from the repository root:  python3 test_unit_preferences.py
"""
import json
from pathlib import Path

from rhoella import CldrError, set_cldr_data, unit_preference, unit_preferences

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads(
    (ROOT / "fixtures" / "cldr" / "unit-preferences-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        if case["kind"] == "preferences":
            got = unit_preferences(case["locale"])
        elif case["kind"] == "preference":
            got = unit_preference(case["category"], case["locale"], case["usage"])
        else:
            raise AssertionError(f"unknown oracle kind {case['kind']}")
        assert got == case["want"], (
            f"{case['kind']} {case['locale']} "
            f"{case.get('category', '')}/{case.get('usage', '')}: "
            f"{got!r} != {case['want']!r}")
        checked += 1
    assert checked == 3972


def test_the_laws():
    assert unit_preferences("en")["length"]["default"] == [
        {"unit": "mile"}, {"unit": "foot"}, {"unit": "inch"}]
    assert unit_preference("length", "en", "road") == [
        {"unit": "mile", "geq": 0.5},
        {"unit": "foot", "geq": 100.0},
        {"unit": "foot", "geq": 10.0},
        {"unit": "foot"},
    ]
    assert unit_preference("area", "en", "land") == [{"unit": "acre"}]
    assert unit_preference("area", "en", "land-agriculture-grain") == \
        unit_preference("area", "en", "land")
    assert unit_preference("length", "en", "person-height-imperial") == \
        unit_preference("length", "en", "person-height")
    assert unit_preference("length", "en", "unknown-usage-name") == \
        unit_preference("length", "en")
    assert unit_preferences("en-001")["length"]["default"] == [
        {"unit": "kilometer"}, {"unit": "meter"}, {"unit": "centimeter"}]
    assert unit_preferences("fr-CA")["length"]["person-height"] == [
        {"unit": "foot-and-inch", "geq": 3.0}, {"unit": "inch"}]
    assert unit_preferences("ja")["temperature"]["default"] == [{"unit": "celsius"}]
    assert unit_preferences("fr-FR") == unit_preferences("fr")
    assert unit_preferences("zh-Hant-TW") == unit_preferences("zh-Hant")
    assert unit_preferences("xx") is None
    assert unit_preference("length", "xx") is None
    try:
        unit_preference("bogus", "en")
        raise AssertionError("the unknown category must be loud")
    except CldrError as error:
        assert str(error) == (
            'unknown unit category "bogus" (area, concentration, consumption, '
            "duration, energy, force, length, mass, mass-density, power, "
            "pressure, speed, temperature, volume, year-duration)"), str(error)


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_unit_preferences: ok")

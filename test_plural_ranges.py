"""The plural-ranges parity (rhoella/rhoella#187): the host surface's
plural_range must match the Ruby reference exactly across the oracle
cases (4,932 rows) — the per-locale category-pair tables, the numeric
derivation through the plural rules, the subtag ladder and the TR35
default (the end category) — plus the loud unknown-category contract.

Run from the repository root:  python3 test_plural_ranges.py
"""
import json
from pathlib import Path

from rhoella import CldrError, plural_range, set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "plural-ranges-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        got = plural_range(case["start"], case["end"], case["locale"])
        assert got == case["want"], (
            f"{case['kind']} {case['locale']} {case['start']}+{case['end']}: "
            f"{got!r} != {case['want']!r}"
        )
        checked += 1
    assert checked == 4932


def test_the_laws():
    assert plural_range(1, 2, "en") == "other"
    assert plural_range(1, 2, "ru") == "few"
    assert plural_range(1, 5, "ru") == "many"
    assert plural_range(21, 22, "ru") == "few"
    assert plural_range(0, 1, "ar") == "zero"
    assert plural_range("one", "other", "en") == "other"
    assert plural_range("one", "one", "en") == "one"
    # The TR35 default: the end category.
    assert plural_range("zero", "two", "en") == "two"
    assert plural_range(1, 2, "bo") == "other"
    assert plural_range(1, 2, "xx") == "other"
    assert plural_range("one", "few", "xx") == "few"
    # The subtag ladder.
    assert plural_range(1, 2, "en-US") == "other"
    assert plural_range(1, 2, "ru-RU") == "few"
    try:
        plural_range("bogus", 2, "en")
        raise AssertionError("the unknown category must be loud")
    except CldrError as error:
        assert str(error) == 'unknown plural category "bogus"', str(error)


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_plural_ranges: ok")

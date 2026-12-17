"""The day-period rules parity (rhoella/rhoella#199): the host surface's
day_period_rules and day_period must match the Ruby reference exactly
across the oracle cases (1,523 rows) — the rule tables per locale, the
time-to-period evaluation (fixed at points first, then the covering
interval), the selection variant, the ladder and the TR35 am/pm
fallback.

Run from the repository root:  python3 test_day_periods.py
"""
import json
from pathlib import Path

from rhoella import CldrError, day_period, day_period_rules, set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "day-periods-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        if case["kind"] == "rules":
            got = day_period_rules(case["locale"])
        elif case["kind"] == "day_period":
            got = day_period(case["time"], case["locale"], case["type"])
        else:
            raise AssertionError(f"unknown oracle kind {case['kind']}")
        assert got == case["want"], (
            f"{case['kind']} {case['locale']} {case.get('time', '')}: "
            f"{got!r} != {case['want']!r}"
        )
        checked += 1
    assert checked == 1523


def test_the_laws():
    assert day_period("00:00", "en") == "midnight"
    assert day_period("00:01", "en") == "morning1"
    assert day_period("12:00", "en") == "noon"
    assert day_period("12:01", "en") == "afternoon1"
    assert day_period("21:00", "en") == "night1"
    assert day_period("23:00", "bg") == "night1"
    assert day_period("03:59", "bg") == "night1"
    assert day_period("04:00", "bg") == "morning1"
    assert day_period("23:00", "ja") == "night2"
    assert day_period("12:00", "en", "selection") == "afternoon1"
    assert day_period("00:00", "en", "selection") == "morning1"
    assert day_period("10:00", "be") == "am"
    assert day_period("13:00", "be") == "pm"
    assert day_period("12:00", "xx") == "pm"
    assert day_period_rules("be") is None
    assert day_period_rules("xx") is None
    try:
        day_period("12:00", "en", "other")
        raise AssertionError("the unknown type must be loud")
    except CldrError as error:
        assert str(error) == 'unknown day period rule type "other" (format, selection)', str(error)
    try:
        day_period("25:00", "en")
        raise AssertionError("the malformed time must be loud")
    except CldrError as error:
        assert str(error) == 'invalid time "25:00" (HH:MM, 00:00-23:59)', str(error)


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_day_periods: ok")

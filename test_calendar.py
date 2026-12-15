"""The non-gregorian calendar parity (rhoella/rhoella#169): the host
surface's calendar_symbols(locale, calendar) must match the Ruby
reference exactly across the oracle cases — 204 full symbol tables
(17 calendars x the 12 CORE_LOCALES) and 1,632 month-1 probes (96
locales x 17 calendars) — plus the subtag ladder, the unknown-calendar
loudness and the locale-miss nil.

Run from the repository root:  python3 test_calendar.py
"""
import json
from pathlib import Path

from rhoella import CldrError, calendar_symbols, set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "calendar-oracle.json").read_text())

UNKNOWN_MESSAGE = (
    'unknown calendar "mayan" (gregorian, buddhist, chinese, coptic, dangi, '
    "ethiopic, ethiopic-amete-alem, hebrew, indian, islamic, islamic-civil, "
    "islamic-rgsa, islamic-tbla, islamic-umalqura, japanese, persian, roc)"
)


def _month1(locale, calendar=None):
    table = calendar_symbols(locale) if calendar is None else calendar_symbols(locale, calendar)
    if table is None:
        return None
    return table["months"]["format"]["wide"].get("1")


def test_oracle_cases():
    checked = 0
    tables = 0
    for case in oracle["cases"]:
        if case["kind"] == "table":
            got = calendar_symbols(case["locale"], case["calendar"])
            assert got == case["want"], f"table {case['locale']} {case['calendar']}"
            tables += 1
        elif case["kind"] == "month":
            got = _month1(case["locale"], case["calendar"])
            assert got == case["want"], (
                f"month {case['locale']} {case['calendar']}: {got!r} != {case['want']!r}"
            )
        else:
            raise AssertionError(f"unknown oracle kind {case['kind']}")
        checked += 1
    assert tables == 204
    assert checked == 1836


def test_the_laws():
    assert _month1("en") == "January"
    assert _month1("en", "gregorian") == "January"
    assert _month1("en", "hebrew") == "Tishri"
    assert _month1("en", "islamic") == "Muharram"
    assert _month1("zh", "chinese") == "正月"
    assert _month1("en-US", "buddhist") == "January"
    assert calendar_symbols("en", "chinese")["eras"] == {
        "wide": {},
        "abbreviated": {},
        "narrow": {},
    }
    assert calendar_symbols("en", "japanese")["eras"]["abbreviated"]["236"] == "Reiwa"
    assert (
        calendar_symbols("en", "hebrew")["months"]["format"]["wide"]["7-yeartype-leap"]
        == "Adar II"
    )
    assert calendar_symbols("xx", "buddhist") is None
    try:
        calendar_symbols("en", "mayan")
        raise AssertionError("the unknown calendar must be loud")
    except CldrError as error:
        assert str(error) == UNKNOWN_MESSAGE, str(error)


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_calendar: ok")

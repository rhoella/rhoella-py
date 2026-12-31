"""The Fluent NUMBER and DATETIME builtins (rhoella/rhoella#441): the
oracle replay of testsuite/semantics/expected/fluent-functions.json —
166 NUMBER cases (the Intl.NumberFormat option subset: fraction and
significant digits, signDisplay, style percent/currency/unit,
notation scientific/engineering/compact, numberingSystem, useGrouping)
and 133 DATETIME cases (dateStyle/timeStyle, component skeletons, hour
cycles, timeZoneName, day periods, CldrError where the package lacks
the locale) — plus named checks of the contract.

The Rust core gains these functions in the next core bump, so the
script forces the pure-Python engine (RHOELLA_ENGINE=ruby): the oracle
must never route through an older native core.

Run from the repository root:  python3 test_fluent_functions.py
"""
import json
import os
import sys
from pathlib import Path

os.environ["RHOELLA_ENGINE"] = "ruby"

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from rhoella import Bundle, CldrError, Error, load_cldr_data  # noqa: E402

FIXTURES = ROOT / "fixtures" / "cldr"
load_cldr_data(FIXTURES)

ORACLE = json.loads(
    (ROOT / "testsuite" / "semantics" / "expected" / "fluent-functions.json")
    .read_text(encoding="utf-8"))


def fmt(pattern, variables=None):
    return Bundle().add_resource("m = " + pattern).format("m", variables or {})


# ---- the oracle replay -------------------------------------------------------

checked = 0
per_family = {}
for family, cases in ORACLE.items():
    assert cases, f"{family}: empty oracle family"
    per_family[family] = len(cases)
    for case_id, entry in cases.items():
        try:
            value = fmt(entry["pattern"], entry["vars"])
        except Error as error:
            assert entry.get("error") == type(error).__name__, (
                f"{family}/{case_id}: expected error {entry.get('error')!r}, "
                f"got {type(error).__name__}: {error}")
            assert entry.get("error_message") == str(error), (
                f"{family}/{case_id}: error message differs\n"
                f"  expected: {entry.get('error_message')!r}\n"
                f"  got:      {str(error)!r}")
        else:
            assert entry.get("error") is None, (
                f"{family}/{case_id}: expected {entry['error']} error, got {value!r}")
            assert value == entry["expected"], (
                f"{family}/{case_id}: expected {entry['expected']!r}, got {value!r}")
        checked += 1

assert per_family.get("number", 0) >= 166, f"number oracle coverage collapsed: {per_family}"
assert per_family.get("datetime", 0) >= 133, f"datetime oracle coverage collapsed: {per_family}"
print(f"python fluent functions oracle: {checked} cases match the ruby reference "
      f"({per_family.get('number')} NUMBER, {per_family.get('datetime')} DATETIME)")

# ---- named contract checks (the Ruby spec's headline assertions) -------------

# NUMBER: style percent / currency / unit
assert fmt('{ NUMBER($n, style: "percent") }', {"n": "0.5"}) == "50%"
assert fmt('{ NUMBER($n, style: "percent") }', {"n": "0.1234"}) == "12%"
assert fmt('{ NUMBER($n, style: "currency", currency: "USD") }', {"n": "1234.5"}) == "$1,234.50"
assert fmt('{ NUMBER($n, style: "currency", currency: "USD") }', {"n": "-1234.5"}) == "-$1,234.50"
assert fmt('{ NUMBER($n, style: "currency", currency: "JPY") }', {"n": "1234.5"}) == "¥1,235"
assert fmt('{ NUMBER($n, style: "currency", currency: "EUR", locale: "de") }',
           {"n": "1234.5"}) == "1.234,50\u00a0€"
assert fmt('{ NUMBER($n, style: "currency", currency: "USD", currencyDisplay: "name") }',
           {"n": "1234.5"}) == "1,234.50 US dollars"
assert fmt('{ NUMBER($n, style: "unit", unit: "kilometer", unitDisplay: "long") }',
           {"n": 2}) == "2 kilometers"
assert fmt('{ NUMBER($n, style: "unit", unit: "kilometer-per-hour") }',
           {"n": "12.5"}) == "12.5 km/h"
assert fmt('{ NUMBER($n, style: "unit", unit: "megabyte", unitDisplay: "narrow") }',
           {"n": 3}) == "3MB"

# NUMBER: currency minor units and the locale's negative subpattern
assert fmt('{ NUMBER($n, style: "currency", currency: "USD") }', {"n": "1.005"}) == "$1.01"
assert fmt('{ NUMBER($n, style: "currency", currency: "KWD") }', {"n": "1234.5"}) == "KWD1,234.500"
assert fmt('{ NUMBER($n, style: "currency", currency: "CHF", locale: "de-CH") }',
           {"n": "-1234.5"}) == "CHF-1'234.50"

# NUMBER: scientific, engineering and compact notation
assert fmt('{ NUMBER($n, notation: "scientific") }', {"n": 1234}) == "1.234E3"
assert fmt('{ NUMBER($n, notation: "scientific") }', {"n": "0.00123"}) == "1.23E-3"
assert fmt('{ NUMBER($n, notation: "scientific") }', {"n": 0}) == "0E0"
assert fmt('{ NUMBER($n, notation: "engineering") }', {"n": 12345}) == "12.345E3"
assert fmt('{ NUMBER($n, notation: "engineering") }', {"n": 1234567}) == "1.235E6"
assert fmt('{ NUMBER($n, notation: "scientific", locale: "hi") }', {"n": 1234}) == "1.234E3"
assert fmt('{ NUMBER($n, notation: "scientific", locale: "lo") }', {"n": 1234}) == "1,234E3"
assert fmt('{ NUMBER($n, notation: "compact") }', {"n": 1234}) == "1.2K"
assert fmt('{ NUMBER($n, notation: "compact") }', {"n": 12345}) == "12K"
assert fmt('{ NUMBER($n, notation: "compact") }', {"n": 123456}) == "120K"
assert fmt('{ NUMBER($n, notation: "compact", compactDisplay: "long") }',
           {"n": 1234}) == "1.2 thousand"
assert fmt('{ NUMBER($n, notation: "compact", locale: "de") }', {"n": 1234}) == "1.200"
assert fmt('{ NUMBER($n, notation: "compact", locale: "de") }',
           {"n": 1000000}) == "1\u00a0Mio."
assert fmt('{ NUMBER($n, notation: "compact", compactDisplay: "long", locale: "fr") }',
           {"n": 1000}) == "mille"
assert fmt('{ NUMBER($n, notation: "compact", compactDisplay: "long", locale: "ru") }',
           {"n": 1000}) == "1 тысяча"
assert fmt('{ NUMBER($n, notation: "compact", compactDisplay: "long", locale: "de") }',
           {"n": 1000000}) == "1 Million"
assert fmt('{ NUMBER($n, notation: "compact", locale: "ja") }', {"n": 12345}) == "1.2万"
assert fmt('{ NUMBER($n, notation: "compact", style: "currency", currency: "USD") }',
           {"n": 1234}) == "$1.2K"
assert fmt('{ NUMBER($n, notation: "compact", style: "unit", unit: "kilometer") }',
           {"n": 1234}) == "1.2K km"

# NUMBER: significant digits
assert fmt("{ NUMBER($n, maximumSignificantDigits: 3) }", {"n": "123456"}) == "123,000"
assert fmt("{ NUMBER($n, minimumSignificantDigits: 3) }", {"n": "1.5"}) == "1.50"
assert fmt("{ NUMBER($n, minimumSignificantDigits: 3) }", {"n": 0}) == "0.00"
assert fmt("{ NUMBER($n, maximumSignificantDigits: 2) }", {"n": "0.0012345"}) == "0.0012"
assert fmt("{ NUMBER($n, maximumSignificantDigits: 3, maximumFractionDigits: 1) }",
           {"n": "123.456"}) == "123"

# NUMBER: signDisplay
assert fmt('{ NUMBER($n, signDisplay: "always") }', {"n": 5}) == "+5"
assert fmt('{ NUMBER($n, signDisplay: "always") }', {"n": 0}) == "+0"
assert fmt('{ NUMBER($n, signDisplay: "always") }', {"n": -5}) == "-5"
assert fmt('{ NUMBER($n, signDisplay: "never") }', {"n": -5}) == "5"
assert fmt('{ NUMBER($n, signDisplay: "exceptZero") }', {"n": 0}) == "0"
assert fmt('{ NUMBER($n, signDisplay: "exceptZero") }', {"n": "-0"}) == "-0"
assert fmt('{ NUMBER($n, signDisplay: "exceptZero") }', {"n": 5}) == "+5"

# NUMBER: numberingSystem
assert fmt('{ NUMBER($n, locale: "ar", numberingSystem: "arab") }',
           {"n": "1234.5"}) == "١٬٢٣٤٫٥"
assert fmt('{ NUMBER($n, locale: "hi", numberingSystem: "deva") }',
           {"n": "1234567.5"}) == "१,२३४,५६७.५"
assert fmt('{ NUMBER($n, locale: "ar", numberingSystem: "latn") }', {"n": "1234.5"}) == "1,234.5"
assert fmt('{ NUMBER($n, numberingSystem: "roman") }', {"n": "5"}) == "NUMBER()"

# NUMBER: the NUMBER() fallback and loud CldrError
assert fmt('{ NUMBER($n, style: "money") }', {"n": 5}) == "NUMBER()"
assert fmt('{ NUMBER($n, notation: "log") }', {"n": 5}) == "NUMBER()"
assert fmt('{ NUMBER($n, signDisplay: "bogus") }', {"n": 5}) == "NUMBER()"
assert fmt('{ NUMBER($n, maximumFractionDigits: "x") }', {"n": 5}) == "NUMBER()"
assert fmt('{ NUMBER($n, style: "currency") }', {"n": 5}) == "NUMBER()"
assert fmt('{ NUMBER($n, style: "unit") }', {"n": 5}) == "NUMBER()"
try:
    fmt('{ NUMBER($n, style: "unit", unit: "widget") }', {"n": 5})
except CldrError as error:
    assert "no unit \"widget\"" in str(error), str(error)
else:
    raise AssertionError("expected CldrError for an unknown unit")
assert fmt('{ NUMBER($n, bogus: "x") }', {"n": 5}) == "5"

# DATETIME: dateStyle / timeStyle
assert fmt("{ DATETIME($d) }", {"d": "2026-12-30"}) == "12/30/2026"
assert fmt('{ DATETIME($d, dateStyle: "medium") }', {"d": "2026-12-30"}) == "Dec 30, 2026"
assert fmt('{ DATETIME($d, dateStyle: "full", locale: "de") }',
           {"d": "2026-12-30"}) == "Mittwoch, 30. Dezember 2026"
assert fmt('{ DATETIME($d, timeStyle: "short") }',
           {"d": "2026-12-30T15:04:05"}) == "3:04\u202fPM"
assert fmt('{ DATETIME($d, timeStyle: "full", locale: "de") }',
           {"d": "2026-12-30T15:04:05"}) == "15:04:05 Koordinierte Weltzeit"
assert fmt('{ DATETIME($d, dateStyle: "long", timeStyle: "medium") }',
           {"d": "2026-12-30T15:04:05"}) == "December 30, 2026, 3:04:05\u202fPM"
assert fmt('{ DATETIME($d, dateStyle: "medium", timeStyle: "short", locale: "ja") }',
           {"d": "2026-12-30T15:04:05"}) == "2026/12/30 15:04"

# DATETIME: ISO-8601 input; an offset converts the instant to UTC
assert fmt('{ DATETIME($d, dateStyle: "short", timeStyle: "short") }',
           {"d": "2026-12-30T23:30:00-05:00"}) == "12/31/26, 4:30\u202fAM"
assert fmt('{ DATETIME($d, dateStyle: "medium") }',
           {"d": "2026-12-30T00:30:00+09:00"}) == "Dec 29, 2026"
assert fmt('{ DATETIME($d, timeStyle: "medium") }',
           {"d": "2026-12-30T15:04:05Z"}) == "3:04:05\u202fPM"
assert fmt('{ DATETIME($d, timeStyle: "short") }', {"d": "2026-12-30T15:04"}) == "3:04\u202fPM"

# DATETIME: component options through the CLDR skeletons
assert fmt('{ DATETIME($d, weekday: "long", month: "short", day: "numeric") }',
           {"d": "2026-01-05"}) == "Monday, Jan 5"
assert fmt('{ DATETIME($d, year: "numeric", month: "long", day: "numeric", locale: "de") }',
           {"d": "2026-01-05"}) == "5. Januar 2026"
assert fmt('{ DATETIME($d, year: "numeric", month: "long", day: "numeric", locale: "ja") }',
           {"d": "2026-01-05"}) == "2026年1月5日"
assert fmt('{ DATETIME($d, year: "numeric", month: "2-digit", day: "2-digit") }',
           {"d": "2026-01-05"}) == "01/05/2026"
assert fmt('{ DATETIME($d, year: "2-digit", month: "numeric", day: "numeric") }',
           {"d": "2026-01-05"}) == "1/5/26"
assert fmt('{ DATETIME($d, era: "long", year: "numeric") }',
           {"d": "2026-01-05"}) == "2026 Anno Domini"
assert fmt('{ DATETIME($d, hour: "numeric", minute: "numeric") }',
           {"d": "2026-12-30T15:04:05"}) == "3:04\u202fPM"
assert fmt('{ DATETIME($d, hour: "numeric", minute: "numeric", locale: "de") }',
           {"d": "2026-12-30T05:04:05"}) == "05:04"
assert fmt('{ DATETIME($d, hour: "numeric", minute: "numeric", hour12: "false") }',
           {"d": "2026-12-30T05:04:05"}) == "05:04"
assert fmt('{ DATETIME($d, hour: "numeric", minute: "numeric", hourCycle: "h24") }',
           {"d": "2026-12-30T00:04:05"}) == "24:04"
assert fmt('{ DATETIME($d, hour: "numeric", minute: "numeric", second: "numeric", fractionalSecondDigits: 3) }',
           {"d": "2026-12-30T15:04:05.123"}) == "3:04:05.123\u202fPM"
assert fmt('{ DATETIME($d, hour: "numeric", dayPeriod: "long") }',
           {"d": "2026-12-30T15:04:05"}) == "3 in the afternoon"
assert fmt('{ DATETIME($d, month: "short", day: "numeric", hour: "numeric", minute: "numeric") }',
           {"d": "2026-01-05T15:04:05"}) == "Jan 5, 3:04\u202fPM"

# DATETIME: the UTC zone names for timeZoneName
assert fmt('{ DATETIME($d, hour: "numeric", minute: "numeric", timeZoneName: "short") }',
           {"d": "2026-12-30T15:04:05"}) == "3:04\u202fPM UTC"
assert fmt('{ DATETIME($d, hour: "numeric", minute: "numeric", timeZoneName: "long", locale: "de") }',
           {"d": "2026-12-30T15:04:05"}) == "15:04 Koordinierte Weltzeit"
assert fmt('{ DATETIME($d, hour: "numeric", minute: "numeric", timeZoneName: "longOffset") }',
           {"d": "2026-12-30T15:04:05"}) == "3:04\u202fPM GMT+00:00"
assert fmt('{ DATETIME($d, hour: "numeric", minute: "numeric", timeZoneName: "shortGeneric") }',
           {"d": "2026-12-30T15:04:05"}) == "3:04\u202fPM GMT+0"
assert fmt('{ DATETIME($d, dateStyle: "medium", timeZone: "UTC") }',
           {"d": "2026-12-30"}) == "Dec 30, 2026"

# DATETIME: unsupported shapes fall back to DATETIME()
assert fmt("{ DATETIME($d) }", {"d": "soon"}) == "DATETIME()"
assert fmt("{ DATETIME($d) }", {"d": "2026-02-30"}) == "DATETIME()"
assert fmt("{ DATETIME($d) }", {"d": "2026-12-30 15:04"}) == "DATETIME()"
assert fmt('{ DATETIME($d, dateStyle: "medium", year: "numeric") }',
           {"d": "2026-12-30"}) == "DATETIME()"
assert fmt('{ DATETIME($d, hour: "numeric", timeZone: "Europe/Berlin") }',
           {"d": "2026-12-30T15:04:05"}) == "DATETIME()"
assert fmt('{ DATETIME($d, second: "numeric", fractionalSecondDigits: 2) }',
           {"d": "2026-12-30T15:04:05"}) == "DATETIME()"
assert fmt('{ DATETIME($d, minute: "numeric") }', {"d": "2026-12-30T15:04:05"}) == "DATETIME()"

# DATETIME: an unknown locale raises CldrError
try:
    fmt('{ DATETIME($d, dateStyle: "medium", locale: "xx") }', {"d": "2026-12-30"})
except CldrError as error:
    assert "no baked calendar symbols for locale \"xx\"" in str(error), str(error)
else:
    raise AssertionError("expected CldrError for an unknown locale")

print("python fluent functions: contract checks pass")

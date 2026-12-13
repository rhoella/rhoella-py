"""The relative-date vocabulary: the pure readers and the native lane
must match the Ruby reference exactly across the oracle cases — field
display names, the exact relatives (a locale that lacks an exact form
is a lookup miss → None), and the future/past relative-time patterns
(the count derives the plural category; the {0} stays the host's to
fill), with the subtag-ladder fallback (None for a locale the package
lacks).

Run from the repository root:  python3 test_date_fields.py
"""
import json
from pathlib import Path

from rhoella import date_field_name, relative_date, relative_time_pattern, CldrError
from rhoella import set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "date-fields-oracle.json").read_text())

checked = 0
for case in oracle["cases"]:
    kind, locale, field = case["kind"], case["locale"], case["field"]
    if kind == "name":
        got = date_field_name(field, locale)
    elif kind == "relative":
        got = relative_date(field, case["offset"], locale)
    else:
        got = relative_time_pattern(field, case["count"], locale, case["direction"])
    assert got == case["want"], f"{kind} {locale}/{field}: expected {case['want']!r}, got {got!r}"
    checked += 1

# The loud contract: an unknown field, category or direction; a field
# with no relative-time patterns at all; the lookup-miss law; and the
# subtag ladder (no → None).
def loud(fn, fragment):
    try:
        fn()
    except CldrError as e:
        assert fragment in str(e), f"{fragment}: unexpected error {e}"
        return
    raise AssertionError(f"{fragment}: the loud contract did not raise")


assert date_field_name("day", "no") is None, \
    "the subtag ladder: `no` must resolve to None (the package carries nb)"
assert relative_date("day", -2, "en") is None, \
    "an offset the locale lacks an exact form for is a lookup miss"
loud(lambda: date_field_name("decade", "en-US"), 'unknown date field "decade"')
loud(lambda: relative_time_pattern("day", "many-ish", "en-US"), "unknown plural category")
loud(lambda: relative_time_pattern("day", "1", "en-US", "now"), "unknown relative direction")
loud(lambda: relative_time_pattern("weekday", "1", "en-US"), 'no "one" future pattern')

assert checked > 2_900, f"oracle coverage collapsed: {checked}"
print(f"python date fields: {checked} oracle cases match the reference")

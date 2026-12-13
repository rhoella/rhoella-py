"""The date/time format patterns: the pure readers and the native lane
must match the Ruby reference exactly across the oracle cases — the
twelve standard patterns (date/time/datetime × full/long/medium/short;
a datetime pattern composes date and time through {1}/{0}, which stay
the host's to fill) and the availableFormats skeleton lookups, with
the subtag-ladder fallback (None for a locale the package lacks).

Run from the repository root:  python3 test_date_formats.py
"""
import json
from pathlib import Path

from rhoella import date_pattern, date_skeleton, CldrError
from rhoella import set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "date-formats-oracle.json").read_text())

checked = 0
for case in oracle["cases"]:
    kind, locale = case["kind"], case["locale"]
    if kind == "pattern":
        got = date_pattern(locale, case["date_kind"], case["width"])
    else:
        got = date_skeleton(locale, case["skeleton"])
    assert got == case["want"], \
        f"{kind} {locale}/{case.get('date_kind') or case.get('skeleton')}/{case.get('width', '')}"
    checked += 1

# The loud contract: an unknown kind or width; the subtag ladder
# (no → None); and the skeleton lookup-miss law.
def loud(fn, fragment):
    try:
        fn()
    except CldrError as e:
        assert fragment in str(e), f"{fragment}: unexpected error {e}"
        return
    raise AssertionError(f"{fragment}: the loud contract did not raise")


assert date_pattern("no") is None, \
    "the subtag ladder: `no` must resolve to None (the package carries nb)"
assert date_skeleton("xx", "yMd") is None, "the subtag ladder: xx must resolve to None"
assert date_skeleton("en", "no-such-skeleton") is None, \
    "a skeleton the locale lacks is a lookup miss, not an error"
loud(lambda: date_pattern("en-US", "week"), 'unknown date kind "week"')
loud(lambda: date_pattern("en-US", "date", "tiny"), 'unknown date format "tiny"')

assert checked > 600, f"oracle coverage collapsed: {checked}"
print(f"python date formats: {checked} oracle cases match the reference")

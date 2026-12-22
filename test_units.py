"""Unit-vocabulary parity (the units-domain model): the pure-Python
CLDR reader's unit_name / unit_pattern / unit_compound_pattern must
match the Ruby reference exactly across the oracle cases
(fixtures/cldr/units-oracle.json) — display names, per-count patterns
(the count derives the plural category through the package's rules),
the compound patterns, and the subtag-ladder fallback (None for a
locale the package lacks).

Run from the repository root:  python3 test_units.py
"""
import json
from pathlib import Path

from rhoella import unit_name, unit_pattern, unit_compound_pattern, CldrError
from rhoella import set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "units-oracle.json").read_text(encoding="utf-8"))

checked = 0
for case in oracle["cases"]:
    kind, locale, form, want = case["kind"], case["locale"], case["form"], case["want"]
    if kind == "name":
        got = unit_name(case["unit"], locale, form)
    elif kind == "pattern":
        got = unit_pattern(case["unit"], case["count"], locale, form)
    elif kind == "compound":
        got = unit_compound_pattern(case["compound"], case.get("count"), locale, form)
    else:
        raise AssertionError(f"unknown oracle kind {kind!r}")
    assert got == want, f"{kind} {locale}/{form} {case}: expected {want!r}, got {got!r}"
    checked += 1

# The loud contract: unknown form, unit, compound, category; the count
# on per; and the subtag ladder (no → None — the package carries nb).
def loud(fn, fragment):
    try:
        fn()
    except CldrError as e:
        assert fragment in str(e), f"{fragment}: unexpected error {e}"
        return
    raise AssertionError(f"{fragment}: the loud contract did not raise")


assert unit_name("length-kilometer", "no", "long") is None, \
    "the subtag ladder: `no` must resolve to None (the package carries nb)"
assert unit_compound_pattern("per", None, "xx", "long") is None, \
    "the subtag ladder: xx must resolve to None"
loud(lambda: unit_name("no-such-unit"), 'no unit "no-such-unit"')
loud(lambda: unit_name("length-kilometer", "en-US", "wide"), "unknown unit form")
loud(lambda: unit_compound_pattern("square", None, "en-US", "long"), "unknown unit compound")
loud(lambda: unit_compound_pattern("per", "1", "en-US", "long"), "takes no count")
loud(lambda: unit_pattern("length-kilometer", "many-ish", "en-US", "long"),
     "unknown plural category")

assert checked > 6000, f"oracle coverage collapsed: {checked}"
print(f"python units: {checked} oracle cases match the reference")

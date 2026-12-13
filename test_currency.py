"""The currency vocabulary: the pure readers and the native lane must
match the Ruby reference exactly across the oracle cases — display
names, the standard and narrow symbols (CLDR's fallback laws: narrow
takes standard, a currency without a symbol takes its ISO code),
per-count amount patterns composed as "{0} <name>", and the
subtag-ladder fallback (None for a locale the package lacks).

Run from the repository root:  python3 test_currency.py
"""
import json
from pathlib import Path

from rhoella import currency_name, currency_symbol, currency_pattern, CldrError
from rhoella import set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "currency-oracle.json").read_text())

checked = 0
for case in oracle["cases"]:
    kind, locale, code = case["kind"], case["locale"], case["code"]
    if kind == "name":
        got = currency_name(code, locale)
    elif kind == "symbol":
        got = currency_symbol(code, locale, form=case["form"])
    else:
        got = currency_pattern(code, case["count"], locale)
    assert got == case["want"], f"{kind} {locale}/{code}: expected {case['want']!r}, got {got!r}"
    checked += 1

# The loud contract: an unknown form or category, a currency the
# package does not carry; and the subtag ladder (no → None).
def loud(fn, fragment):
    try:
        fn()
    except CldrError as e:
        assert fragment in str(e), f"{fragment}: unexpected error {e}"
        return
    raise AssertionError(f"{fragment}: the loud contract did not raise")


assert currency_name("USD", "no") is None, \
    "the subtag ladder: `no` must resolve to None (the package carries nb)"
loud(lambda: currency_name("ZZZ"), 'no currency "ZZZ"')
loud(lambda: currency_symbol("USD", "en-US", "wide"), "unknown currency form")
loud(lambda: currency_pattern("USD", "many-ish", "en-US"), "unknown plural category")

# The CLDR symbol fallback law, pinned beside the oracle rows.
assert currency_symbol("TRY", "fr") == "TRY", \
    "the symbol fallback: a currency without a symbol resolves to its ISO code"

assert checked > 3_800, f"oracle coverage collapsed: {checked}"
print(f"python currencies: {checked} oracle cases match the reference")

"""The derived number-format record parity (the plurimath reader
surface, rhoella-cldr#1): the pure readers and the native lane must
match the Ruby reference exactly across the oracle records — the latn
symbols, the minimum grouping digits, the grouping sizes, and the
patterns map (decimal / percent / currency — the ¤ placeholder stays
the host's to fill), with the subtag-ladder fallback (None for a
locale the package lacks).

Run from the repository root:  python3 test_number_format.py
"""
import json
from pathlib import Path

from rhoella import load_cldr_data
from rhoella.cldr import number_format

ROOT = Path(__file__).resolve().parent
load_cldr_data(ROOT / "fixtures" / "cldr")

oracle = json.loads((ROOT / "fixtures" / "cldr" / "number-format-oracle.json").read_text())

checked = 0
for locale, want in oracle["records"].items():
    # The PURE reader pins the derivation (the native lane gets it when
    # the PyO3 module rebuilds against the released crate —
    # test_native_cldr compares the binding against this same surface).
    got = number_format(locale)
    if want is None:
        assert got is None, f"number_format {locale} must be None (the subtag ladder)"
    else:
        assert got == want, f"number_format {locale}: expected {want!r}, got {got!r}"
    checked += 1

# The completion wave's headline: the percent and currency patterns
# ride the record (CLDR's non-ASCII spaces baked verbatim).
fr = number_format("fr")["patterns"]
assert fr["percent"] == "#,##0 %", f"fr percent: {fr['percent']!r}"
assert fr["currency"] == "#,##0.00 ¤", f"fr currency: {fr['currency']!r}"

assert checked >= 25, f"oracle coverage collapsed: {checked}"
print(f"python number formats: {checked} locale records match the reference")

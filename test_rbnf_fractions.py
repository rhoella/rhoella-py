"""The RBNF fraction subset (rhoella/rhoella#170): a render per public
ruleset × fractional sample must match the Ruby reference exactly, or
the UnsupportedRuleError where the ruleset has no applicable fraction
rule.

Run from the repository root:  python3 test_rbnf_fractions.py
"""
import json
from pathlib import Path

from rhoella import spellout, ordinal, set_cldr_data
from rhoella.rbnf import UnsupportedRuleError

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "rbnf-fractions-oracle.json").read_text())

checked = 0
rendered = 0
for case in oracle["cases"]:
    locale, ruleset, number = case["locale"], case["ruleset"], case["n"]
    surface = ordinal if "ordinal" in ruleset else spellout
    if case.get("error"):
        try:
            surface(number, locale=locale, ruleset=ruleset)
            raise AssertionError(f"fraction {locale}/{ruleset}/{number}: expected an unsupported error")
        except UnsupportedRuleError:
            pass
    else:
        got = surface(number, locale=locale, ruleset=ruleset)
        assert got == case["want"], f"fraction {locale}/{ruleset}/{number}: {got!r} != {case['want']!r}"
        rendered += 1
    checked += 1

assert checked > 5000, f"fraction oracle coverage collapsed: {checked}"
print(f"python rbnf fractions: {checked} oracle cases match the reference ({rendered} renders)")

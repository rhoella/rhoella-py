"""The RBNF ruleset surface (discovery + the evaluator's reach): the
pure readers and the native lane must match the Ruby reference exactly
across the oracle cases — the discovery tables per locale (the public
rulesets; private %% rulesets stay out) and a render per public
ruleset × integer sample. The oracle records no unsupported row: the
evaluator's subset covers every public ruleset the package carries.

Run from the repository root:  python3 test_rbnf.py
"""
import json
from pathlib import Path

from rhoella import rbnf_rulesets, spellout, ordinal, CldrError
from rhoella import set_cldr_data
from rhoella.rbnf import UnsupportedRuleError

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "rbnf-oracle.json").read_text())

checked = 0
rendered = 0
for case in oracle["cases"]:
    kind, locale = case["kind"], case["locale"]
    if kind == "rulesets":
        got = rbnf_rulesets(locale)["rulesets"]
        assert got == case["want"], f"rulesets {locale}: {got} != {case['want']}"
    elif kind == "roles":
        got = rbnf_rulesets(locale)["roles"]
        assert got == case["want"], f"roles {locale}: {got!r} != {case['want']!r}"
    else:
        ruleset, number = case["ruleset"], case["n"]
        surface = ordinal if "ordinal" in ruleset else spellout
        try:
            got = surface(number, locale=locale, ruleset=ruleset)
        except UnsupportedRuleError as e:
            raise AssertionError(f"render {locale}/{ruleset}/{number} raised: {e}") from e
        assert got == case["want"], \
            f"render {locale}/{ruleset}/{number}: expected {case['want']!r}, got {got!r}"
        rendered += 1
    checked += 1

# The loud contract: a locale the package lacks raises CldrError
# carrying the reference's message (the rbnf family's law).
try:
    rbnf_rulesets("xx")
    raise AssertionError("the loud contract did not raise")
except CldrError as e:
    assert 'no baked rbnf data for locale "xx"' in str(e), f"unexpected error: {e}"

# A fractional number is loud through both citation surfaces, with the
# reference's message (the pure evaluator and the host pre-check agree).
for call in (lambda: spellout(1.5), lambda: ordinal(1.5)):
    try:
        call()
        raise AssertionError("the fractional contract did not raise")
    except UnsupportedRuleError as e:
        assert str(e) == "not an integer: 1.5", f"unexpected error: {e}"

assert checked > 14_000, f"oracle coverage collapsed: {checked}"
assert rendered > 14_000, f"render coverage collapsed: {rendered}"
print(f"python rbnf: {checked} oracle cases match the reference ({rendered} renders)")

"""The display-name setting vocabulary parity (rhoella/rhoella#171):
display_name (key/type kinds) and code_pattern must match the Ruby
reference exactly across the oracle cases — the BCP 47 extension-key
names, the compound "key@value" type names, the "Language: {0}" code
patterns (the {0} stays the host's), and the quiet None lookups.

Run from the repository root:  python3 test_display_kinds.py
"""
import json
from pathlib import Path

from rhoella import code_pattern, display_name, CldrError, set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "display-kinds-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        if case["kind"] == "name":
            got = display_name(case["code"], case["locale"], case["display_kind"])
        elif case["kind"] == "code_pattern":
            got = code_pattern(case["pattern_kind"], case["locale"])
        else:
            raise AssertionError(f"unknown oracle kind {case['kind']}")
        assert got == case["want"], (
            f"{case['kind']} {case['locale']} {case.get('code', case.get('pattern_kind'))}: "
            f"{got!r} != {case['want']!r}"
        )
        checked += 1
    assert checked > 200, f"oracle coverage collapsed: {checked}"


def test_the_laws():
    assert display_name("calendar", "en-US", "key") == "Calendar"
    assert display_name("calendar@buddhist", "en-US", "type") == "Buddhist Calendar"
    assert code_pattern("language", "en-US") == "Language: {0}"
    assert display_name("nosuch", "en-US", "key") is None
    assert display_name("calendar@nosuch", "en-US", "type") is None
    assert display_name("no-at-sign", "en-US", "type") is None
    assert code_pattern("language", "no") is None
    try:
        display_name("x", "en-US", "font")
        raise AssertionError("the unknown kind must be loud")
    except CldrError as err:
        assert "unknown display-name kind" in str(err), str(err)
    try:
        code_pattern("font", "en-US")
        raise AssertionError("the unknown kind must be loud")
    except CldrError as err:
        assert "unknown code pattern kind" in str(err), str(err)


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_display_kinds: ok")

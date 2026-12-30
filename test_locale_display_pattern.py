"""The locale-display-pattern parity (rhoella/rhoella#437): the host
surface's locale_display_pattern must match the Ruby reference exactly
across the oracle cases (106 rows) — every baked locale's three
patterns, the subtag ladder rows and the unknown-locale None.

Run from the repository root:  python3 test_locale_display_pattern.py
"""
import json
from pathlib import Path

from rhoella import locale_display_pattern, set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads(
    (ROOT / "fixtures" / "cldr" / "locale-display-pattern-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        got = locale_display_pattern(case["locale"])
        assert got == case["want"], (
            f"{case['kind']} {case['locale']}: {got!r} != {case['want']!r}")
        checked += 1
    assert checked == 106


def test_the_laws():
    assert locale_display_pattern("en") == {
        "locale_pattern": "{0} ({1})",
        "locale_separator": "{0}, {1}",
        "locale_key_type_pattern": "{0}: {1}",
    }
    zh = locale_display_pattern("zh")
    assert zh["locale_pattern"] == "{0}\uFF08{1}\uFF09"
    assert zh["locale_separator"] == "{0}\uFF0C{1}"
    assert zh["locale_key_type_pattern"] == "{0}\uFF1A{1}"
    assert locale_display_pattern("fr")["locale_key_type_pattern"] == "{0}\u202f: {1}"
    assert locale_display_pattern("fr-FR") == locale_display_pattern("fr")
    assert locale_display_pattern("xx") is None


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_locale_display_pattern: ok")

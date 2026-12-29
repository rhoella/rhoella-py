"""The number-patterns parity (rhoella/rhoella#436): the host surface's
number_patterns must match the Ruby reference exactly across the oracle
cases (107 rows) — every baked locale's record (scientific pattern,
rational patterns, misc patterns), the subtag ladder rows and the
unknown-locale None.

Run from the repository root:  python3 test_number_patterns.py
"""
import json
from pathlib import Path

from rhoella import number_patterns, set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads(
    (ROOT / "fixtures" / "cldr" / "number-patterns-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        got = number_patterns(case["locale"])
        assert got == case["want"], (
            f"{case['kind']} {case['locale']}: {got!r} != {case['want']!r}")
        checked += 1
    assert checked == 107


def test_the_laws():
    en = number_patterns("en")
    assert en["locale"] == "en"
    assert en["scientific_pattern"] == "#E0"
    assert en["rational_pattern"] == "{0}\u2044{1}"
    assert en["rational_integer_pattern"] == "{0}\u202f{1}"
    assert en["rational_integer_pattern_alt"] == "{0}\u2060{1}"
    assert en["rational_usage"] == "sometimes"
    assert en["misc_patterns"] == {
        "approximately": "~{0}", "atLeast": "{0}+",
        "atMost": "\u2264{0}", "range": "{0}\u2013{1}",
    }
    assert number_patterns("hi")["scientific_pattern"] == "[#E0]"
    ar = number_patterns("ar")
    assert ar["rational_integer_pattern_alt"] == "{1}\u202f{0}\u2060"
    assert ar["misc_patterns"]["atLeast"] == "+{0}"
    assert number_patterns("ja")["misc_patterns"]["approximately"] == "約 {0}"
    assert number_patterns("fr-FR") == number_patterns("fr")
    assert number_patterns("xx") is None


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_number_patterns: ok")

"""The date interval formats: the pure readers (and the native lane
when the PyO3 addon is built) must match the Ruby reference exactly
across the oracle cases — the skeleton greatest-difference maps, the
composed patterns (a difference the skeleton lacks resolves to the
locale's intervalFormatFallback), the fallback templates across the
script set, and the subtag-ladder fallback (None for a locale the
package lacks). The {0}/{1} placeholders stay the host's to fill.

Run from the repository root:  python3 test_date_intervals.py
"""
import json
from pathlib import Path

from rhoella import date_interval_pattern, date_interval_patterns, interval_format_fallback
from rhoella import set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "date-intervals-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        kind = case["kind"]
        locale = case["locale"]
        if kind == "patterns":
            got = date_interval_patterns(locale, case["skeleton"])
        elif kind == "pattern":
            got = date_interval_pattern(locale, case["skeleton"], case["diff"])
        elif kind == "fallback":
            got = interval_format_fallback(locale)
        else:
            raise AssertionError(f"unknown oracle kind {kind}")
        assert got == case["want"], (
            f"{kind} {locale}/{case.get('skeleton')}/{case.get('diff')}: {got!r} != {case['want']!r}"
        )
        checked += 1
    assert checked > 1_000, f"oracle coverage collapsed: {checked}"


def test_the_composition_law():
    # A difference the skeleton lacks resolves to the LOCALE's own
    # fallback template — CLDR 49 carries U+2009 THIN SPACE around the
    # en dash, byte-exact.
    thin = " "
    assert date_interval_pattern("en-US", "yMMMd", "q") == f"{{0}}{thin}–{thin}{{1}}"
    assert date_interval_pattern("ja", "yMMMd", "q") == "{0}～{1}"
    assert date_interval_pattern("en-US", "yMMMd", "d") == f"MMM d{thin}–{thin}d, y"
    # Quiet lookups.
    assert date_interval_patterns("en-US", "nosuch") is None
    assert date_interval_pattern("en-US", "nosuch", "d") is None
    assert interval_format_fallback("no") is None
    assert date_interval_patterns("no", "yM") is None


if __name__ == "__main__":
    test_oracle_cases()
    test_the_composition_law()
    print("test_date_intervals: ok")

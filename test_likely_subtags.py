"""The likely-subtags parity (rhoella/rhoella#209): the host surface's
maximize_locale and minimize_locale must match the Ruby reference exactly
across the oracle cases (1,156 rows) — TR35's Add Likely Subtags lookup
order, the Zzzz/ZZ stripping, the und filling and the Remove Likely
Subtags trials.

Run from the repository root:  python3 test_likely_subtags.py
"""
import json
from pathlib import Path

from rhoella import CldrError, maximize_locale, minimize_locale, set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads(
    (ROOT / "fixtures" / "cldr" / "likely-subtags-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        if case["kind"] == "maximize":
            got = maximize_locale(case["locale"])
        elif case["kind"] == "minimize":
            got = minimize_locale(case["locale"], case["favor"])
        else:
            raise AssertionError(f"unknown oracle kind {case['kind']}")
        assert got == case["want"], (
            f"{case['kind']} {case['locale']}: {got!r} != {case['want']!r}")
        checked += 1
    assert checked == 1156


def test_the_laws():
    assert maximize_locale("en") == "en-Latn-US"
    assert maximize_locale("zh-TW") == "zh-Hant-TW"
    assert maximize_locale("und-TW") == "zh-Hant-TW"
    assert maximize_locale("und-Arab-AF") == "fa-Arab-AF"
    assert maximize_locale("en-ZZ") == "en-Latn-US"
    assert maximize_locale("en-Latn-US") == "en-Latn-US"
    assert maximize_locale("EN-us") == "en-Latn-US"
    assert maximize_locale("en_US") == "en-Latn-US"
    assert maximize_locale("xx") is None
    assert minimize_locale("zh-Hant") == "zh-TW"
    assert minimize_locale("zh-TW") == "zh-TW"
    assert minimize_locale("zh-TW", "script") == "zh-Hant"
    assert minimize_locale("sr-ME") == "sr-ME"
    assert minimize_locale("de-Latn-DE") == "de"
    assert minimize_locale("xx") is None
    try:
        minimize_locale("en", "x")
        raise AssertionError("the unknown favor must be loud")
    except CldrError as error:
        assert str(error) == 'unknown minimize favor "x" (region, script)', str(error)


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_likely_subtags: ok")

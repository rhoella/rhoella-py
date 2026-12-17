"""The parent-locales parity (rhoella/rhoella#206): the host surface's
parent_locale and collation_parent must match the Ruby reference exactly
across the oracle cases (359 rows) — the explicit overrides, the
nonlikelyScript rule, the default truncation and the collation overrides.

Run from the repository root:  python3 test_parent_locales.py
"""
import json
from pathlib import Path

from rhoella import collation_parent, parent_locale, set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads(
    (ROOT / "fixtures" / "cldr" / "parent-locales-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        if case["kind"] == "parent_locale":
            got = parent_locale(case["locale"])
        elif case["kind"] == "collation_parent":
            got = collation_parent(case["locale"])
        else:
            raise AssertionError(f"unknown oracle kind {case['kind']}")
        assert got == case["want"], (
            f"{case['kind']} {case['locale']}: {got!r} != {case['want']!r}")
        checked += 1
    assert checked == 359


def test_the_laws():
    assert parent_locale("en-AU") == "en-001"
    assert parent_locale("es-AR") == "es-419"
    assert parent_locale("zh-Hant") == "und"
    assert parent_locale("zh-Hant-MO") == "zh-Hant-HK"
    assert parent_locale("hi-Latn") == "en-IN"
    assert parent_locale("en-US") == "en"
    assert parent_locale("en_GB") == "en-001"
    assert parent_locale("en-Latn-US") == "en-Latn"
    assert parent_locale("en-Latn") == "en"
    assert parent_locale("ru-Latn") == "und"
    assert parent_locale("en") == "und"
    assert parent_locale("und") == "und"
    assert parent_locale("xx-YY") == "xx"
    assert parent_locale("xx") == "und"
    assert parent_locale("zh-Hant-TW") == "zh-Hant"
    assert collation_parent("yue") == "zh-Hant"
    assert collation_parent("yue-CN") == "zh-Hans"
    assert collation_parent("yue-Hant-CN") is None
    assert collation_parent("en") is None


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_parent_locales: ok")

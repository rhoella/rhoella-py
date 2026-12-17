"""The locale-aliases parity (rhoella/rhoella#215): the host surface's
canonical_locale must match the Ruby reference exactly across the oracle
cases (891 rows) — the Alias Rules loop, the BCP47 legacy rules, the
Territory Exception and the syntax canonicalization.

Run from the repository root:  python3 test_locale_aliases.py
"""
import json
from pathlib import Path

from rhoella import canonical_locale, set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads(
    (ROOT / "fixtures" / "cldr" / "locale-aliases-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        got = canonical_locale(case["locale"])
        assert got == case["want"], (
            f"{case['kind']} {case['locale']}: {got!r} != {case['want']!r}")
        checked += 1
    assert checked == 891


def test_the_laws():
    assert canonical_locale("iw") == "he"
    assert canonical_locale("sh-RS") == "sr-Latn-RS"
    assert canonical_locale("en-UK") == "en-GB"
    assert canonical_locale("zh-guoyu") == "zh"
    assert canonical_locale("ru-SU") == "ru-RU"
    assert canonical_locale("uk-SU") == "uk-UA"
    assert canonical_locale("en-SU") == "en-RU"
    assert canonical_locale("und-hepburn-heploc") == "und-alalc97"
    assert canonical_locale("zh-cmn-Hans") == "zh-Hans"
    assert canonical_locale("i-mingo") == "see-x-i-mingo"
    assert canonical_locale("EN-us") == "en-US"
    assert canonical_locale("en-scouse-fonipa") == "en-fonipa-scouse"
    assert canonical_locale("Latn-US") == "und-Latn-US"
    assert canonical_locale("root") == "root"


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_locale_aliases: ok")

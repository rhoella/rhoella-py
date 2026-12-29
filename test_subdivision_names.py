"""The subdivision-names parity (rhoella/rhoella#435): the host surface's
subdivision_names / subdivision_name must match the Ruby reference
exactly across the oracle cases (122 rows) — every baked locale's record,
the subtag ladder rows, the localized gb* names and the unknown
code/locale None.

Run from the repository root:  python3 test_subdivision_names.py
"""
import json
from pathlib import Path

from rhoella import set_cldr_data, subdivision_name, subdivision_names

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads(
    (ROOT / "fixtures" / "cldr" / "subdivision-names-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        if case["kind"] == "subdivision_name":
            got = subdivision_name(case["code"], case["locale"])
            assert got == case["want"], (
                f"{case['kind']} {case['code']} {case['locale']}: {got!r} != {case['want']!r}")
        else:
            got = subdivision_names(case["locale"])
            assert got == case["want"], (
                f"{case['kind']} {case['locale']}: {got!r} != {case['want']!r}")
        checked += 1
    assert checked == 122


def test_the_laws():
    en = subdivision_names("en")
    assert en["locale"] == "en"
    assert en["inherited_from"] == "en"
    assert len(en["names"]) == 5425
    assert en["names"]["ad02"] == "Canillo"
    assert en["names"]["gbeng"] == "England"
    assert subdivision_name("usca", "en-US") == "California"
    assert subdivision_name("gbeng", "fr") == "Angleterre"
    assert subdivision_name("gbwls", "ja") == "ウェールズ"
    assert subdivision_name("ad02", "de") is None
    assert subdivision_name("zzzz", "en") is None
    assert subdivision_name("gbeng", "bo") is None
    assert subdivision_name("gbeng", "xx") is None
    assert subdivision_names("en-GB")["inherited_from"] == "en"
    assert subdivision_names("en-GB")["names"] == en["names"]
    assert subdivision_names("fr-FR") == subdivision_names("fr")
    assert subdivision_names("xx") is None
    assert subdivision_names("bo") is None


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_subdivision_names: ok")

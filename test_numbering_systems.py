"""The numbering-systems parity (rhoella/rhoella#218): the host surface's
numbering_system / numbering_systems / default_numbering_system /
other_numbering_systems must match the Ruby reference exactly across the
oracle cases (312 rows) — the 97 system records, the per-locale default
and other maps, the subtag ladder and the unknown-code / unknown-locale
nils — plus the whole registry.

Run from the repository root:  python3 test_numbering_systems.py
"""
import json
from pathlib import Path

from rhoella import (default_numbering_system, numbering_system,
                     numbering_systems, other_numbering_systems,
                     set_cldr_data)

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads(
    (ROOT / "fixtures" / "cldr" / "numbering-systems-oracle.json").read_text())


def test_oracle_cases():
    assert numbering_systems() == oracle["registry"]
    checked = 0
    for case in oracle["cases"]:
        kind = case["kind"]
        if kind in ("system", "unknown_system"):
            got = numbering_system(case["code"])
            assert got == case["want"], (kind, case["code"], got)
        elif kind in ("default", "ladder_default", "unknown_locale_default"):
            assert default_numbering_system(case["locale"]) == case["want"], (
                kind, case["locale"])
        elif kind in ("other", "ladder_other", "unknown_locale_other"):
            assert other_numbering_systems(case["locale"]) == case["want"], (
                kind, case["locale"])
        else:
            raise AssertionError(f"unknown oracle kind {kind}")
        checked += 1
    assert checked == 312


def test_the_laws():
    assert numbering_system("latn") == {"type": "numeric", "digits": "0123456789"}
    assert numbering_system("arab") == {"type": "numeric", "digits": "٠١٢٣٤٥٦٧٨٩"}
    assert numbering_system("roman") == {"type": "algorithmic", "rules": "roman-upper"}
    assert numbering_system("hans") == {
        "type": "algorithmic", "rules": "zh/SpelloutRules/spellout-cardinal"}
    assert numbering_system("nope") is None
    assert len(numbering_systems()) == 97
    assert default_numbering_system("bn") == "beng"
    assert default_numbering_system("fa") == "arabext"
    assert default_numbering_system("mr") == "deva"
    assert default_numbering_system("my") == "mymr"
    assert other_numbering_systems("zh") == {
        "native": "hanidec", "traditional": "hans", "finance": "hansfin"}
    assert other_numbering_systems("ja") == {
        "native": "latn", "traditional": "jpan", "finance": "jpanfin"}
    assert other_numbering_systems("en") == {"native": "latn"}
    assert default_numbering_system("zh-Hant-TW") == "latn"
    assert other_numbering_systems("zh-Hant-TW") == other_numbering_systems("zh-Hant")
    assert default_numbering_system("xx") is None
    assert other_numbering_systems("xx") is None


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_numbering_systems: ok")

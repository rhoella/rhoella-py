"""The grammatical-features parity (rhoella/rhoella#236): the host surface's
grammatical_features / grammatical_derivations / person_list_gender /
grammatical_data must match the Ruby reference exactly across the oracle
cases (154 rows) — the 61 nominal-target locales plus the ladder and
unknown probes — plus the whole record.

Run from the repository root:  python3 test_grammatical_features.py
"""
import json
from pathlib import Path

from rhoella import (grammatical_data, grammatical_derivations, grammatical_features,
                     person_list_gender, set_cldr_data)

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads(
    (ROOT / "fixtures" / "cldr" / "grammatical-features-oracle.json").read_text())


def test_oracle_cases():
    assert grammatical_data() == oracle["grammatical_data"]
    checked = 0
    for case in oracle["cases"]:
        if case["kind"] == "features":
            got = grammatical_features(case["locale"])
        elif case["kind"] == "derivations":
            got = grammatical_derivations(case["locale"])
        elif case["kind"] == "person_list_gender":
            got = person_list_gender(case["locale"])
        else:
            raise AssertionError(case["kind"])
        assert got == case["want"], (case["kind"], case["locale"], got)
        checked += 1
    assert checked == 154


def test_the_laws():
    assert grammatical_features("de") == {
        "grammatical_case": ["nominative", "genitive", "dative", "accusative"],
        "grammatical_gender": ["masculine", "feminine", "neuter"],
    }
    assert grammatical_features("en") == {}
    assert grammatical_features("xx") is None
    assert grammatical_features("de-AT") == grammatical_features("de")
    assert grammatical_features("ru")["units"]["grammatical_case"] == [
        "nominative", "accusative", "dative", "genitive", "prepositional", "instrumental",
    ]
    assert grammatical_derivations("de")["derive_compound"]["gender"]["times"] == "1"
    assert grammatical_derivations("fr")["derive_compound"]["gender"]["times"] == "0"
    assert grammatical_derivations("es") == grammatical_derivations("und")
    assert grammatical_derivations("de-AT") == grammatical_derivations("de")
    assert person_list_gender("es") == "maleTaints"
    assert person_list_gender("is") == "mixedNeutral"
    assert person_list_gender("en") == "neutral"
    assert person_list_gender("zh-Hant-TW") == "maleTaints"
    assert person_list_gender("nb-NO") is None
    assert len(grammatical_data()["locales"]) == 61
    assert len(grammatical_data()["derivations"]) == 3
    assert len(grammatical_data()["person_list_gender"]) == 55


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_grammatical_features: ok")

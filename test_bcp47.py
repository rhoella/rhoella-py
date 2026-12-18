"""The BCP 47 keywords and subdivision/zone aliases parity
(rhoella/rhoella#242): the host surface's bcp47_keyword / bcp47_keywords /
subdivision_alias / zone_alias must match the Ruby reference exactly
across the oracle cases (232 rows) plus the whole keyword registry.

Run from the repository root:  python3 test_bcp47.py
"""
import json
from pathlib import Path

from rhoella import (bcp47_keyword, bcp47_keywords, subdivision_alias,
                     zone_alias, set_cldr_data)

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "bcp47-oracle.json").read_text())


def test_oracle_cases():
    assert bcp47_keywords() == oracle["bcp47_keywords"]
    checked = 0
    for case in oracle["cases"]:
        if case["kind"] == "keyword":
            got = bcp47_keyword(case["key"])
        elif case["kind"] == "subdivision_alias":
            got = subdivision_alias(case["code"])
        elif case["kind"] == "zone_alias":
            got = zone_alias(case["zone"])
        else:
            raise AssertionError(case["kind"])
        assert got == case["want"], (case["kind"], case.get("key") or case.get("code") or case.get("zone"), got)
        checked += 1
    assert checked == 232


def test_the_laws():
    ca = bcp47_keyword("ca")
    assert ca["description"] == "Calendar algorithm key"
    assert ca["alias"] == "calendar"
    assert ca["values"]["gregory"] == {"description": "Gregorian calendar", "alias": "gregorian"}
    assert ca["values"]["buddhist"] == {"description": "Thai Buddhist calendar"}
    assert ca["values"]["islamicc"] == {
        "description": "Civil (algorithmic) Arabic calendar",
        "alias": "islamic-civil", "deprecated": True, "preferred": "islamic-civil",
    }
    assert bcp47_keyword("m0")["description"].startswith("Transform extension mechanism")
    assert bcp47_keyword("zz") is None
    keywords = bcp47_keywords()
    assert len(keywords["u"]) == 29
    assert len(keywords["t"]) == 8
    assert subdivision_alias("cn11") == {"replacement": "cnbj", "reason": "deprecated"}
    assert subdivision_alias("lud")["replacement"] == "lucl ludi lurd luvd luwi"
    assert subdivision_alias("cn99") is None
    assert zone_alias("Africa/Timbuktu") == {"replacement": "Africa/Bamako", "reason": "deprecated"}
    assert zone_alias("CST6CDT")["replacement"] == "America/Chicago"
    assert zone_alias("America/Nope") is None


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_bcp47: ok")

"""The territory-containment parity (rhoella/rhoella#221): the host
surface's territory_containment / territory_contains / territory_containers
must match the Ruby reference exactly across the oracle cases (371 rows)
— the 35 container records, the contains lists, the inverse containers
and the unknown-code nil/empty rows.

Run from the repository root:  python3 test_territory_containment.py
"""
import json
from pathlib import Path

from rhoella import (set_cldr_data, territory_containers,
                     territory_containment, territory_contains)

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads(
    (ROOT / "fixtures" / "cldr" / "territory-containment-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        kind = case["kind"]
        code = case["code"]
        if kind in ("containment", "unknown_containment"):
            got = territory_containment(code)
        elif kind in ("contains", "unknown_contains"):
            got = territory_contains(code)
        elif kind in ("containers", "unknown_containers"):
            got = territory_containers(code)
        else:
            raise AssertionError(f"unknown oracle kind {kind}")
        assert got == case["want"], (kind, code, got)
        checked += 1
    assert checked == 371


def test_the_laws():
    assert territory_containment("001") == {
        "contains": ["019", "002", "150", "142", "009"],
        "grouping": ["EU", "EZ", "UN"],
        "deprecated": ["QU"],
    }
    assert territory_containment("003") == {
        "contains": ["021", "013", "029"],
        "is_grouping": True,
    }
    assert territory_contains("021") == ["BM", "CA", "GL", "PM", "US"]
    assert territory_containment("US") is None
    assert territory_contains("US") is None
    assert territory_containers("US") == ["021", "UN"]
    assert territory_containers("005") == ["019", "419"]
    assert territory_containers("019") == ["001"]
    assert territory_containers("DE") == ["155", "EU", "EZ", "UN"]
    assert territory_containers("001") == []
    assert territory_containers("ZZ") == []


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_territory_containment: ok")

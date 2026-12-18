"""The subdivision-containment parity (rhoella/rhoella#227): the host
surface's subdivision_contains / subdivision_container /
subdivision_containment must match the Ruby reference exactly across the
oracle cases (5,464 rows) — the 413 container contains lists, the 5,046
subdivision container lookups and the unknown probes — plus the whole
map.

Run from the repository root:  python3 test_subdivision_containment.py
"""
import json
from pathlib import Path

from rhoella import (set_cldr_data, subdivision_container,
                     subdivision_containment, subdivision_contains)

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads(
    (ROOT / "fixtures" / "cldr" / "subdivision-containment-oracle.json").read_text())


def test_oracle_cases():
    assert subdivision_containment() == oracle["containment"]
    checked = 0
    for case in oracle["cases"]:
        kind = case["kind"]
        if kind in ("contains", "unknown_contains"):
            got = subdivision_contains(case["code"])
        elif kind in ("container", "unknown_container"):
            got = subdivision_container(case["code"])
        else:
            raise AssertionError(f"unknown oracle kind {kind}")
        assert got == case["want"], (kind, case["code"], got)
        checked += 1
    assert checked == 5464


def test_the_laws():
    assert subdivision_contains("GB") == ["gbeng", "gbnir", "gbsct", "gbwls"]
    assert subdivision_contains("aznx") == [
        "azbab", "azcul", "azkan", "aznv", "azord", "azsad", "azsah", "azsar"]
    assert subdivision_contains("ZZ") is None
    assert subdivision_contains("usak") is None
    assert subdivision_container("usak") == "US"
    assert subdivision_container("azbab") == "aznx"
    assert subdivision_container("aznx") == "AZ"
    assert subdivision_container("US") is None
    assert len(subdivision_containment()) == 413


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_subdivision_containment: ok")

"""The windows-zones parity (rhoella/rhoella#224): the host surface's
windows_zone / windows_zones / windows_zone_name must match the Ruby
reference exactly across the oracle cases (1,102 rows) — the 142 zone
defaults, the 505 territory entries, the fallback probes, the unknown
zone names, the 445 IANA reverse lookups and the unknown IANA ids —
plus the whole registry.

Run from the repository root:  python3 test_windows_zones.py
"""
import json
from pathlib import Path

from rhoella import (set_cldr_data, windows_zone, windows_zone_name,
                     windows_zones)

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads(
    (ROOT / "fixtures" / "cldr" / "windows-zones-oracle.json").read_text())


def test_oracle_cases():
    assert windows_zones() == oracle["zones"]
    checked = 0
    for case in oracle["cases"]:
        kind = case["kind"]
        if kind in ("zone", "unknown_zone"):
            got = windows_zone(case["windows"])
        elif kind in ("zone_territory", "fallback"):
            got = windows_zone(case["windows"], case["territory"])
        elif kind in ("zone_name", "unknown_zone_name"):
            got = windows_zone_name(case["iana"])
        else:
            raise AssertionError(f"unknown oracle kind {kind}")
        assert got == case["want"], (
            kind, case.get("windows") or case.get("iana"), got)
        checked += 1
    assert checked == 1102


def test_the_laws():
    assert windows_zone("Eastern Standard Time") == ["America/New_York"]
    assert windows_zone("Eastern Standard Time", "CA") == [
        "America/Toronto", "America/Iqaluit"]
    assert windows_zone("Eastern Standard Time", "FR") == ["America/New_York"]
    assert windows_zone("UTC-11", "ZZ") == ["Etc/GMT+11"]
    assert windows_zone("Nope Standard Time") is None
    assert len(windows_zones()) == 142
    assert windows_zone_name("America/New_York") == "Eastern Standard Time"
    assert windows_zone_name("Europe/London") == "GMT Standard Time"
    assert windows_zone_name("Nope/Zone") is None


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_windows_zones: ok")

"""The time zone names parity (rhoella/rhoella#184): the host surface's
time_zone_name, time_zone_exemplar_city, metazone_name, time_zone_formats
and time_zone_metazone must match the Ruby reference exactly across the
oracle cases (8,197 rows) — the derived zone -> metazone map, the
per-locale format templates, the zone names (zone-specific override then
metazone), the exemplar cities and the metazone names — plus the subtag
ladder, the lookup misses and the loud unknown width/kind.

Run from the repository root:  python3 test_time_zones.py
"""
import json
from pathlib import Path

from rhoella import (
    CldrError,
    metazone_name,
    set_cldr_data,
    time_zone_exemplar_city,
    time_zone_formats,
    time_zone_metazone,
    time_zone_name,
)

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "time-zones-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        kind = case["kind"]
        if kind == "zone_metazone":
            got = time_zone_metazone(case["zone"])
        elif kind == "formats":
            got = time_zone_formats(case["locale"])
        elif kind == "zone_name":
            got = time_zone_name(case["zone"], case["locale"], case["width"], case["tz_kind"])
        elif kind == "exemplar_city":
            got = time_zone_exemplar_city(case["zone"], case["locale"])
        elif kind == "metazone_name":
            got = metazone_name(case["metazone"], case["locale"], case["width"], case["tz_kind"])
        else:
            raise AssertionError(f"unknown oracle kind {kind}")
        assert got == case["want"], (
            f"{kind} {case.get('locale', '')} "
            f"{case.get('zone', case.get('metazone', ''))}: {got!r} != {case['want']!r}"
        )
        checked += 1
    assert checked == 8197


def test_the_laws():
    assert time_zone_metazone("America/New_York") == "America_Eastern"
    assert time_zone_metazone("Antarctica/Palmer") is None
    assert time_zone_name("America/New_York", "en") == "Eastern Time"
    assert time_zone_name("America/New_York", "en", "short", "standard") == "EST"
    assert time_zone_name("America/New_York", "ja") == "米国東部時間"
    assert time_zone_name("Etc/UTC", "en", "long", "standard") == "Coordinated Universal Time"
    assert time_zone_name("Etc/UTC", "en") is None
    assert time_zone_exemplar_city("America/New_York", "ja") == "ニューヨーク"
    assert time_zone_exemplar_city("America/New_York", "en") is None
    assert metazone_name("America_Eastern", "en") == "Eastern Time"
    assert time_zone_name("America/New_York", "xx") is None
    assert time_zone_formats("xx") is None
    assert time_zone_formats("en")["gmt_format"] == "GMT{0}"
    assert time_zone_formats("en")["fallback_format"] == "{1} ({0})"
    try:
        time_zone_name("America/New_York", "en", "wide")
        raise AssertionError("the unknown width must be loud")
    except CldrError as error:
        assert str(error) == 'unknown time zone width "wide" (long, short)', str(error)
    try:
        time_zone_name("America/New_York", "en", "long", "summer")
        raise AssertionError("the unknown kind must be loud")
    except CldrError as error:
        assert str(error) == (
            'unknown time zone kind "summer" (generic, standard, daylight)'
        ), str(error)


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_time_zones: ok")

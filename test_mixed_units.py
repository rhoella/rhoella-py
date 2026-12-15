"""The composed-unit vocabulary parity (rhoella/rhoella#168): the host
surface's unit_sequence, duration_pattern, coordinate_unit_name and
coordinate_unit_pattern must match the Ruby reference exactly across
the oracle cases — the mixed-unit listPattern composition, the
durationUnit patterns, the coordinateUnit display names and direction
templates, the subtag ladder and the misses.

Run from the repository root:  python3 test_mixed_units.py
"""
import json
from pathlib import Path

from rhoella import (
    CldrError,
    coordinate_unit_name,
    coordinate_unit_pattern,
    duration_pattern,
    set_cldr_data,
    unit_sequence,
)

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "mixed-units-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        kind = case["kind"]
        if kind == "sequence":
            got = unit_sequence(case["items"], case["locale"], form=case["form"])
        elif kind == "duration":
            got = duration_pattern(case["type"], case["locale"])
        elif kind == "coordinate_name":
            got = coordinate_unit_name(case["locale"], form=case["form"])
        elif kind == "coordinate_pattern":
            got = coordinate_unit_pattern(
                case["direction"], case["locale"], form=case["form"]
            )
        else:
            raise AssertionError(f"unknown oracle kind {kind}")
        assert got == case["want"], (
            f"{kind} {case['locale']} {case.get('form', case.get('type', case.get('direction')))}: "
            f"{got!r} != {case['want']!r}"
        )
        checked += 1
    assert checked > 800, f"oracle coverage collapsed: {checked}"


def test_the_laws():
    assert unit_sequence(["1 h", "2 min", "3 s"], "de") == "1 h, 2 min und 3 s"
    assert unit_sequence(["1 m", "30 cm"], "xx") == "1 m, 30 cm"
    assert duration_pattern("hms", "en-US") == "h:mm:ss"
    assert coordinate_unit_name("en-US") == "cardinal direction"
    assert coordinate_unit_pattern("east", "en-US", "short") == "{0} E"
    assert coordinate_unit_name("no") is None
    assert duration_pattern("hm", "no") is None

    for call in (
        lambda: unit_sequence(["1 m"], "en-US", "wide"),
        lambda: duration_pattern("msx", "en-US"),
        lambda: coordinate_unit_pattern("up", "en-US"),
    ):
        try:
            call()
            raise AssertionError("the unknown argument must be loud")
        except CldrError:
            pass


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_mixed_units: ok")

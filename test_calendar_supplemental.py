"""The supplemental calendar vocabulary parity (rhoella/rhoella#196): the
host surface's calendar_preference and time_data must match the Ruby
reference exactly across the oracle cases (210 rows) — the per-locale
calendar preference lists and hour-cycle records, the subtag ladder
rows and the unknown-locale None.

Run from the repository root:  python3 test_calendar_supplemental.py
"""
import json
from pathlib import Path

from rhoella import calendar_preference, set_cldr_data, time_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads(
    (ROOT / "fixtures" / "cldr" / "calendar-supplemental-oracle.json").read_text()
)


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        if case["kind"] == "calendar_preference":
            got = calendar_preference(case["locale"])
        elif case["kind"] == "time_data":
            got = time_data(case["locale"])
        else:
            raise AssertionError(f"unknown oracle kind {case['kind']}")
        assert got == case["want"], (
            f"{case['kind']} {case['locale']}: {got!r} != {case['want']!r}"
        )
        checked += 1
    assert checked == 210


def test_the_laws():
    assert calendar_preference("ja") == ["gregorian", "japanese"]
    assert calendar_preference("th") == ["buddhist", "gregorian"]
    assert calendar_preference("zh-Hant") == ["gregorian", "roc", "chinese"]
    assert calendar_preference("en") == ["gregorian"]
    assert time_data("en") == {"preferred": "h", "allowed": ["h", "hb", "H", "hB"]}
    assert time_data("en-GB") == {
        "preferred": "H", "allowed": ["H", "h", "hb", "hB"],
    }
    assert time_data("fr-CA") == {"preferred": "H", "allowed": ["H", "h", "hB"]}
    assert time_data("es") == {
        "preferred": "H", "allowed": ["H", "h", "hB", "hb"],
    }
    assert time_data("es-419")["preferred"] == "h"
    assert calendar_preference("xx") is None
    assert time_data("xx") is None


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_calendar_supplemental: ok")

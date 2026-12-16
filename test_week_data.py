"""The week-data parity (rhoella/rhoella#190): the host surface's
week_data must match the Ruby reference exactly across the oracle
cases (105 rows) — every baked locale's resolved weekData record, the
subtag ladder rows and the unknown-locale None.

Run from the repository root:  python3 test_week_data.py
"""
import json
from pathlib import Path

from rhoella import set_cldr_data, week_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "week-data-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        got = week_data(case["locale"])
        assert got == case["want"], (
            f"{case['kind']} {case['locale']}: {got!r} != {case['want']!r}"
        )
        checked += 1
    assert checked == 105


def test_the_laws():
    assert week_data("en") == {
        "cldr_release": "49.0.0",
        "locale": "en",
        "region": "US",
        "first_day": "sun",
        "min_days": 1,
        "weekend_start": "sat",
        "weekend_end": "sun",
        "week_of_preference": ["weekOfDate", "weekOfMonth"],
    }
    assert week_data("en-GB")["first_day"] == "mon"
    assert week_data("en-GB")["min_days"] == 4
    assert week_data("en-IN")["weekend_start"] == "sun"
    assert week_data("en-IN")["weekend_end"] == "sun"
    assert week_data("ar")["region"] == "EG"
    assert week_data("ar")["weekend_start"] == "fri"
    assert week_data("zh-Hant")["region"] == "TW"
    assert week_data("es-419")["region"] == "419"
    assert week_data("eo")["region"] == "001"
    assert week_data("fr-FR") == week_data("fr")
    assert week_data("zh-Hant-TW") == week_data("zh-Hant")
    assert week_data("xx") is None


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_week_data: ok")

"""The measurement-data parity (rhoella/rhoella#212): the host surface's
measurement_data must match the Ruby reference exactly across the oracle
cases (105 rows) — every baked locale's resolved measurementData record,
the subtag ladder rows and the unknown-locale None.

Run from the repository root:  python3 test_measurement_data.py
"""
import json
from pathlib import Path

from rhoella import measurement_data, set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads(
    (ROOT / "fixtures" / "cldr" / "measurement-data-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        got = measurement_data(case["locale"])
        assert got == case["want"], (
            f"{case['kind']} {case['locale']}: {got!r} != {case['want']!r}")
        checked += 1
    assert checked == 105


def test_the_laws():
    assert measurement_data("en")["measurement_system"] == "US"
    assert measurement_data("en")["paper_size"] == "US-Letter"
    assert measurement_data("en-GB")["measurement_system"] == "UK"
    assert measurement_data("en-CA")["paper_size"] == "US-Letter"
    assert measurement_data("en-001")["measurement_system"] == "metric"
    assert measurement_data("my")["region"] == "MM"
    assert measurement_data("my")["measurement_system"] == "UK"
    assert measurement_data("my")["temperature_system"] == "metric"
    assert measurement_data("fr-FR") == measurement_data("fr")
    assert measurement_data("zh-Hant-TW") == measurement_data("zh-Hant")
    assert measurement_data("xx") is None


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_measurement_data: ok")

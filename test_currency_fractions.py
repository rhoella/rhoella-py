"""The currency fraction metadata parity (rhoella/rhoella#193): the host
surface's currency_fraction must match the Ruby reference exactly across
the oracle cases (82 rows) — the 75 listed codes' resolved fraction
records and the DEFAULT fallback for unlisted codes.

Run from the repository root:  python3 test_currency_fractions.py
"""
import json
from pathlib import Path

from rhoella import currency_fraction, set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads(
    (ROOT / "fixtures" / "cldr" / "currency-fractions-oracle.json").read_text()
)


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        got = currency_fraction(case["code"])
        assert got == case["want"], (
            f"{case['kind']} {case['code']}: {got!r} != {case['want']!r}"
        )
        checked += 1
    assert checked == 82


def test_the_laws():
    assert currency_fraction("JPY") == {
        "digits": 0, "rounding": 0, "cash_digits": 0, "cash_rounding": 0,
    }
    assert currency_fraction("BHD")["digits"] == 3
    assert currency_fraction("CLF")["digits"] == 4
    assert currency_fraction("CAD")["cash_rounding"] == 5
    assert currency_fraction("DKK")["cash_rounding"] == 50
    assert currency_fraction("MRU")["cash_rounding"] == 20
    assert currency_fraction("HUF")["cash_rounding"] == 5
    assert currency_fraction("HUF")["digits"] == 0
    assert currency_fraction("AMD")["cash_digits"] == 0
    assert currency_fraction("AMD")["digits"] == 2
    default = {"digits": 2, "rounding": 0, "cash_digits": 2, "cash_rounding": 0}
    for code in ("USD", "EUR", "GBP", "USN", "ZZZ", "DEFAULT", "usd"):
        assert currency_fraction(code) == default, code


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_currency_fractions: ok")

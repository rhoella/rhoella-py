"""The numbers-families parity (rhoella/rhoella#254, #260, #262): the
host surface's compact_decimal_formats / compact_decimal_pattern,
currency_spacing and number_symbols_for must match the Ruby reference
exactly across the oracle cases (738 rows).

Run from the repository root:  python3 test_numbers_families.py
"""
import json
from pathlib import Path

from rhoella import (compact_decimal_formats, compact_decimal_pattern,
                     currency_spacing, number_symbols_for, set_cldr_data)

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "numbers-families-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        kind = case["kind"]
        if kind == "compact_decimal_formats":
            got = compact_decimal_formats(case["locale"])
        elif kind == "compact_decimal_pattern":
            got = compact_decimal_pattern(case["locale"], case["magnitude"],
                                          case["count"], case["style"])
        elif kind == "currency_spacing":
            got = currency_spacing(case["locale"])
        elif kind == "number_symbols_for":
            got = number_symbols_for(case["locale"], case["numbering_system"])
        else:
            raise AssertionError(kind)
        assert got == case["want"], (kind, case.get("locale"), got)
        checked += 1
    assert checked == 738


def test_the_laws():
    assert compact_decimal_pattern("en", 1000) == "0K"
    assert compact_decimal_pattern("en", "1000000", "other", "long") == "0 million"
    assert compact_decimal_pattern("en", "1000", "few", "short") == "0K"
    assert compact_decimal_pattern("fr", "1000", "1", "long") == "mille"
    assert compact_decimal_pattern("en", "1000", "other", "medium") is None
    assert compact_decimal_pattern("en", "100", "other", "short") is None
    assert compact_decimal_formats("xx") is None
    spacing = currency_spacing("en")
    assert spacing["before_currency"]["insert_between"] == " "
    assert spacing["before_currency"]["surrounding_match"] == "[:digit:]"
    assert currency_spacing("xx") is None
    latn = number_symbols_for("en")
    assert latn["symbols"]["decimal"] == "."
    assert latn["decimal_pattern"] == "#,##0.###"
    assert latn["percent_pattern"] == "#,##0%"
    assert latn["currency_pattern"] == "¤#,##0.00"
    assert number_symbols_for("ar", "arab")["symbols"]["decimal"] == "٫"
    assert number_symbols_for("hi", "deva")["decimal_pattern"] == "#,##,##0.###"
    assert number_symbols_for("en", "arab") is None
    assert number_symbols_for("xx") is None


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_numbers_families: ok")

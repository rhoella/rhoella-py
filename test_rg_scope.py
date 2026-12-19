"""The rg-scope parity (rhoella/rhoella#261): the host surface's rg_scope
must match the Ruby reference exactly — the 16 rgPath declarations of
the CLDR supplemental rgScope.xml, in order.

Run from the repository root:  python3 test_rg_scope.py
"""
import json
from pathlib import Path

from rhoella import rg_scope, set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "rg-scope-oracle.json").read_text())


def test_rg_scope():
    got = rg_scope()
    assert got == oracle["rg_scope"]
    assert len(got) == 16
    assert got[0] == (
        "//supplementalData/currencyData/fractions/info[@iso4217='#'][@digits='*']"
        "[@rounding='*'][@cashDigits='*'][@cashRounding='*']"
    )
    assert "//supplementalData/weekData/firstDay[@day='*'][@territories='#']" in got


if __name__ == "__main__":
    test_rg_scope()
    print("test_rg_scope: ok")

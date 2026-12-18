"""The character-fallbacks parity (rhoella/rhoella#230): the host surface's
character_fallback / character_fallbacks must match the Ruby reference
exactly across the oracle cases (173 rows) — the 169 code point lookups
and the 4 unknown-code probes — plus the whole map.

Run from the repository root:  python3 test_character_fallbacks.py
"""
import json
from pathlib import Path

from rhoella import (character_fallback, character_fallbacks, set_cldr_data)

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads(
    (ROOT / "fixtures" / "cldr" / "character-fallbacks-oracle.json").read_text())


def test_oracle_cases():
    assert character_fallbacks() == oracle["fallbacks"]
    checked = 0
    for case in oracle["cases"]:
        got = character_fallback(case["code"])
        assert got == case["want"], (case["kind"], case["code"], got)
        checked += 1
    assert checked == 173


def test_the_laws():
    assert character_fallback("U+00AD") == ["-"]
    assert character_fallback("U+2015") == ["—", "-"]
    assert character_fallback("U+00A9") == ["(C)"]
    assert character_fallback("U+20B5") == ["¢", "Ȼ", "GHS"]
    assert character_fallback("U+0000") is None
    assert len(character_fallbacks()) == 169


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_character_fallbacks: ok")

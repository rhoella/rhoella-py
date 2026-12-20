"""The runtime collation options and collation search (rhoella/rhoella#270):
the ICU-gated oracle (fixtures/collation-options-oracle.json) — the
option-set signs (flat upper triangle), the optioned sort-key order and
the search vectors — must match the Ruby reference exactly.

Run from the repository root:  python3 test_collation_options.py
"""
import json
from pathlib import Path

from rhoella import (collation_compare, collation_search, collation_sort_key,
                     set_cldr_data_dir)

ROOT = Path(__file__).resolve().parent
set_cldr_data_dir(str(ROOT / "fixtures" / "cldr"))

oracle = json.loads((ROOT / "fixtures" / "collation-options-oracle.json").read_text(encoding="utf-8"))


def sign(value: int) -> str:
    return "-" if value < 0 else "+" if value > 0 else "0"


def test_collation_options():
    locale = oracle["locale"]
    strings = oracle["strings"]
    n = len(strings)
    checked = 0
    for case in oracle["cases"]:
        options = case["options"]
        signs = case["signs"]
        idx = 0
        for i in range(n):
            for j in range(i + 1, n):
                want = signs[idx]
                got = collation_compare(strings[i], strings[j], locale, options)
                assert sign(got) == want, f"{case['name']}: {strings[i]!r} vs {strings[j]!r}"
                ka = collation_sort_key(strings[i], locale, options)
                kb = collation_sort_key(strings[j], locale, options)
                ksign = "-" if ka < kb else "+" if ka > kb else "0"
                assert ksign == want, f"{case['name']}: key order {strings[i]!r} vs {strings[j]!r}"
                idx += 1
                checked += 1
    for case in oracle["search"]:
        got = collation_search(case["haystack"], case["needle"], locale, case["options"])
        want = None if case["want"] is None else tuple(case["want"])
        assert got == want, f"{case['name']}: {got!r} != {want!r}"
    try:
        collation_compare("a", "b", "en", {"bogus": True})
        raise AssertionError("expected an unknown-option error")
    except ValueError:
        pass
    print(
        f"python collation options: {checked} pairs and "
        f"{len(oracle['search'])} search vectors match the reference"
    )


if __name__ == "__main__":
    test_collation_options()

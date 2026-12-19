"""MessageFormat 2 — the v1 core subset (rhoella/rhoella#269): the
oracle cases from the Ruby reference (fixtures/mf2-oracle.json) —
patterns, escapes, placeholders, .input/.local declarations and the
mapped function registry — must be reproduced exactly.

Run from the repository root:  python3 test_mf2.py
"""
import json
from pathlib import Path

from rhoella import set_cldr_data, mf2_format, Mf2SyntaxError

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "mf2-oracle.json").read_text(encoding="utf-8"))


def test_mf2_oracle():
    checked = 0
    for case in oracle["cases"]:
        if case.get("error") == "syntax":
            try:
                mf2_format(case["source"], case["params"], case["locale"])
            except Mf2SyntaxError:
                pass
            else:
                raise AssertionError(f"{case['name']}: expected a syntax error")
        else:
            got = mf2_format(case["source"], case["params"], case["locale"])
            assert got == case["want"], f"{case['name']}: {got!r} != {case['want']!r}"
        checked += 1
    assert checked == len(oracle["cases"])
    print(f"python mf2 oracle: {checked} cases match the ruby reference")


if __name__ == "__main__":
    test_mf2_oracle()

"""MessageFormat 2 — the full specification (rhoella/rhoella#269, #405):
the oracle cases from the Ruby reference (fixtures/mf2-oracle.json,
version 2) — the formatted string, the emitted errors in order, the
structured parts, the data-model errors and the syntax errors — must be
reproduced exactly.

Run from the repository root:  python3 test_mf2.py
"""
import json
from pathlib import Path

from rhoella import (
    Mf2DataModelError,
    Mf2SyntaxError,
    mf2_format,
    mf2_format_parts,
    set_cldr_data,
)

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "mf2-oracle.json").read_text(encoding="utf-8"))
assert oracle["version"] == 2, "the version-2 oracle"


def test_mf2_oracle():
    checked = 0
    for case in oracle["cases"]:
        isolation = "default" if case.get("bidi_isolation") == "default" else "none"
        if case.get("error") == "syntax":
            try:
                mf2_format(case["source"], case["params"], case["locale"], bidi_isolation=isolation)
            except Mf2SyntaxError:
                pass
            else:
                raise AssertionError(f"{case['name']}: expected a syntax error")
        elif case.get("error") == "data-model":
            try:
                mf2_format(case["source"], case["params"], case["locale"], bidi_isolation=isolation)
            except Mf2DataModelError as exc:
                assert exc.type == case["error_type"], f"{case['name']}: {exc.type} != {case['error_type']}"
            else:
                raise AssertionError(f"{case['name']}: expected a data-model error")
        else:
            errors = []
            got = mf2_format(case["source"], case["params"], case["locale"], errors=errors,
                             bidi_isolation=isolation)
            assert got == case["want"], f"{case['name']}: {got!r} != {case['want']!r}"
            assert [e.type for e in errors] == case.get("errors", []), f"{case['name']} errors"
            if "parts" in case:
                part_errors = []
                parts = mf2_format_parts(case["source"], case["params"], case["locale"],
                                         errors=part_errors, bidi_isolation=isolation)
                assert parts == case["parts"], f"{case['name']} parts: {parts!r}"
                assert [e.type for e in part_errors] == case.get("errors", []), f"{case['name']} part errors"
        checked += 1
    assert checked == len(oracle["cases"])
    print(f"python mf2 oracle: {checked} cases match the ruby reference")


if __name__ == "__main__":
    test_mf2_oracle()

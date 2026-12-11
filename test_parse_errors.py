"""The parse-error message vectors: the reference's exact error text.

The vectors (rhoella-testsuite semantics/expected/parse-errors.json)
carry the wording, the inspect form of an expected character, the
ten-back/twenty-forward character window — plus the argument-grammar
value cases. The class-only error vectors let this leg drift to "near"
where the reference says "at" (rhoella-rs#35).

Run from the repository root:  python3 test_parse_errors.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from rhoella import Error, format, load_cldr_data

# The selector cases render through the plural categories: the sealed
# data package must be attached first.
load_cldr_data(ROOT / "fixtures" / "cldr")

cases = json.loads(
    (ROOT / "testsuite" / "semantics" / "expected" / "parse-errors.json").read_text(encoding="utf-8")
)
assert cases, "no parse-error vectors found"
for case_id, case in cases.items():
    try:
        got = format(case["pattern"], case["vars"], case["messages"])
    except Error as error:
        got = f"error: {error}"
    want = f"error: {case['error']}" if "error" in case else case["expected"]
    assert got == want, f"{case_id}: expected {want!r}, got {got!r}"

print(f"python parse-error messages: {len(cases)} cases match the reference")

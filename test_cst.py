"""The CST / streaming oracle (rhoella/rhoella#271): the concrete syntax
tree of the 39 upstream parser fixtures (spans, ids, attribute spans),
the chunked streaming runs and the span-carrying diagnostics — the Ruby
reference oracle in fixtures/cst-oracle.json.

Run from the repository root:  python3 test_cst.py
"""
import json
from pathlib import Path

from rhoella import CstStream, cst_diagnostics, cst_parse, cst_print

ROOT = Path(__file__).resolve().parent
oracle = json.loads((ROOT / "fixtures" / "cst-oracle.json").read_text(encoding="utf-8"))


def test_cst_oracle():
    checked = 0
    for case in oracle["fixtures"]:
        source = case["source"]
        entries = cst_parse(source)
        assert entries == case["entries"], f"{case['name']}: entries"
        pos = 0
        for entry in entries:
            assert entry["span"][0] == pos, f"{case['name']}: gap before {entry['kind']}"
            pos = entry["span"][1]
        assert pos == len(source), f"{case['name']}: tail"
        printed = cst_print(entries)
        assert printed == source, f"{case['name']}: print round-trip"
        assert cst_parse(printed) == entries, f"{case['name']}: reparse"
        checked += 1

    checked_stream = 0
    for case in oracle["stream"]:
        stream = CstStream()
        emitted = []
        for i, chunk in enumerate(case["chunks"]):
            newly = stream.feed(chunk)
            assert len(newly) == case["counts"][i], f"{case['name']}: chunk {i}"
            emitted.extend(newly)
        tail = stream.finish()
        assert len(tail) == case["finish"], f"{case['name']}: finish"
        emitted.extend(tail)
        assert emitted == cst_parse(case["source"]), f"{case['name']}: streamed entries"
        checked_stream += 1

    checked_diag = 0
    for case in oracle["diagnostics"]:
        got = cst_diagnostics(case["source"])
        assert got == case["want"], f"{case['name']}: diagnostics {got!r} != {case['want']!r}"
        checked_diag += 1

    assert checked >= 39
    print(
        f"python cst: {checked} fixtures, {checked_stream} stream cases, "
        f"{checked_diag} diagnostics match"
    )


if __name__ == "__main__":
    test_cst_oracle()

"""Parity test: reproduces the reference vectors exactly.

Run from the repository root:  python3 test_parity.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TESTSUITE = ROOT / "testsuite"

sys.path.insert(0, str(ROOT))
from rhoella import Bundle, Error, load_cldr_data

# The cldr-* vectors render SPELLOUT/ORDINAL/LIST through the default
# registry: the sealed data package must be attached first (the test
# fixture copy — rhoella-cldr v0.1.0 bytes — until the package is cut).
load_cldr_data(ROOT / "fixtures" / "cldr")


def run_case(resource, case_id, expected):
    bundle = Bundle()
    try:
        bundle.add_resource((ROOT / resource).read_text(encoding="utf-8"))
        got = {"message": expected["message"], "vars": expected["vars"],
               "expected": bundle.format(expected["message"],
                                         expected["vars"])}
    except Error as exc:
        got = {"message": expected["message"], "vars": expected["vars"],
               "error": type(exc).__name__}
    assert got == expected, f"{case_id}: {got!r} != {expected!r}"


def upstream_conformance():
    manifest = json.loads(
        (ROOT / "testsuite" / "manifest.json").read_text(encoding="utf-8"))
    for name, entry in manifest.items():
        bundle = Bundle()
        try:
            bundle.add_resource(
                (ROOT / "testsuite" / "upstream" / "fixtures" / name)
                .read_text(encoding="utf-8"))
            ours = "accept"
        except Error:
            ours = "reject"
        assert ours == entry["rhoella"], f"{name}: classification drift"
    print(f"python upstream conformance: {len(manifest)} fixtures match")


def main():
    total = 0
    skipped = 0
    # Per-case resource override; the default resource is core.ftl —
    # mirrors the SSOT vector generator (tools/gen_vectors.rb).
    resources = {
        "term-param": "features.ftl",
        "msg-attr-ref": "features.ftl",
        "term-attr-ref": "features.ftl",
        "attr-selector": "features.ftl",
        "missing-attr-ref": "features.ftl",
        "func-unknown": "features.ftl",
        "func-missing-var": "features.ftl",
        "func-number": "features.ftl",
        "func-number-fraction": "features.ftl",
        "func-number-grouping": "features.ftl",
        "select-plural-one": "features.ftl",
        "select-plural-other": "features.ftl",
        "select-plural-decimal": "features.ftl",
        "select-plural-exact": "features.ftl",
        "null-value-direct": "features.ftl",
        "unicode-U-escape": "features.ftl",
        "unicode-u-escape": "features.ftl",
        "term-shadow": "features.ftl",
        "attr-args-placeable": "features.ftl",
        "nested-placeable": "features.ftl",
        "literal-string-selector": "features.ftl",
        "literal-number-selector": "features.ftl",
        "null-value-ref": "features.ftl",
        "attr-self-ref": "features.ftl",
        "deep-chain": "depth.ftl",
        "unknown-message": "core.ftl",
        "cycle-a": "cycle.ftl",
        "cycle-b": "cycle.ftl",
        "self-cycle": "features.ftl",
        "select-without-default": "select-no-default.ftl",
        "cldr-clause": "cldr.ftl",
        "cldr-clause-ja": "cldr.ftl",
        "cldr-clause-zh": "cldr.ftl",
        "cldr-clause-big": "cldr.ftl",
        "cldr-clause-negative": "cldr.ftl",
        "cldr-annex": "cldr.ftl",
        "cldr-annex-de": "cldr.ftl",
        "cldr-annex-ja": "cldr.ftl",
        "cldr-annex-hundred": "cldr.ftl",
        "cldr-refs": "cldr.ftl",
        "cldr-refs-or": "cldr.ftl",
        "cldr-refs-ja": "cldr.ftl",
        "cldr-refs-zh": "cldr.ftl",
        "cldr-refs-single": "cldr.ftl",
        "cldr-refs-unknown-locale": "cldr.ftl",
        "cldr-spellout-fallback": "cldr.ftl",
        "cldr-ordinal-fallback": "cldr.ftl",
    }

    def resource_for(case_id):
        name = resources.get(case_id, "core.ftl")
        return f"testsuite/semantics/resources/{name}"

    # Explicit skip class (the behavior runners' law: skipped vectors
    # are documented, never silent): the rhoella/rhoella#21
    # registry-wave vectors — the plural-category SELECTORS (a numeric
    # selector falling back to the CLDR category). NUMBER is registered
    # (the func-number vectors run), the null-value ruling landed (the
    # null vectors run), and select-plural-exact runs on exact
    # matching; the three category-matching selectors wait for that
    # wave. The ids pin the vectors — a v0.1.x change to their
    # expectations fails loudly here.
    pending_wave_vectors = {
        "select-plural-one",
        "select-plural-other",
        "select-plural-decimal",
    }

    for name in ("core", "errors"):
        spec = json.loads((ROOT / "testsuite" / "semantics" / "expected" / f"{name}.json")
                          .read_text(encoding="utf-8"))
        for case_id, expected in spec.items():
            if case_id in pending_wave_vectors:
                skipped += 1
                continue
            run_case(resource_for(case_id), case_id, expected)
            total += 1
    print(f"python parity: {total} cases green, {skipped} skipped "
          f"(rhoella/rhoella#21 registry wave pending)")
    upstream_conformance()


if __name__ == "__main__":
    main()

"""Parity test: reproduces the reference vectors exactly.

Run from the repository root:  python3 test_parity.py
"""
import json
import os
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

# The selector-cycle vectors (testsuite v0.1.29, rhoella/rhoella#480)
# pin the render_arg cycle guard. The native core lock (rhoella 0.3.78)
# predates the Rust guard (rhoella-rs PR #152, shipped in core 0.3.79),
# so these cases force the pure-Python engine — like the plural-law pins
# in test_cldr.py — until the next core-lock bump.
PURE_VECTORS = frozenset({
    "selector-cycle-self",
    "selector-cycle-indirect-a",
    "selector-cycle-indirect-b",
})


def run_case(resource, case_id, expected):
    # The optional attribute exercises the reachable ResolutionError; an
    # error records its CLASS and its MESSAGE — the text is contract
    # (this leg rendered 'single-quoted' ids where the reference prints
    # "double" until the vectors pinned the wording).
    attribute = expected.get("attribute")
    saved_engine = os.environ.get("RHOELLA_ENGINE")
    if case_id in PURE_VECTORS:
        os.environ["RHOELLA_ENGINE"] = "ruby"
    try:
        bundle = Bundle()
        try:
            bundle.add_resource((ROOT / resource).read_text(encoding="utf-8"))
            got = {"message": expected["message"], "vars": expected["vars"]}
            if attribute is not None:
                got["attribute"] = attribute
            got["expected"] = bundle.format(expected["message"], expected["vars"],
                                            attribute)
        except Error as exc:
            got = {"message": expected["message"], "vars": expected["vars"]}
            if attribute is not None:
                got["attribute"] = attribute
            got["error"] = type(exc).__name__
            got["error_message"] = str(exc)
    finally:
        if case_id in PURE_VECTORS:
            if saved_engine is None:
                os.environ.pop("RHOELLA_ENGINE", None)
            else:
                os.environ["RHOELLA_ENGINE"] = saved_engine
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
        "missing-attr-reference": "features.ftl",
        "budget-bomb": "bomb.ftl",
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

    for name in ("core", "errors"):
        spec = json.loads((ROOT / "testsuite" / "semantics" / "expected" / f"{name}.json")
                          .read_text(encoding="utf-8"))
        for case_id, expected in spec.items():
            run_case(resource_for(case_id), case_id, expected)
            total += 1
    print(f"python parity: {total} cases green")
    upstream_conformance()


if __name__ == "__main__":
    main()

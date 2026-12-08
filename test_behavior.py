"""Upstream behavior-conformance runner: executes the fluent-rs
behavior fixtures (testsuite/upstream/behavior/*.yaml) against the
vendored engine.

Port of the Ruby reference runner (rhoella/tools/run_behavior.rb) —
the skip semantics, the numeric-coercion rule (actual == expected
rendered as a string) and the traversal order are mirrored exactly.
Fixtures are imported verbatim from projectfluent/fluent-rs @ 0f87afb
(see behavior/IMPORT.md); the yaml schema carries suites → suites →
… → leaves with resources/tests → asserts with expected values and
error types. PyYAML's safe loader supports the aliases and merge keys
the fixtures use.

Run from the repository root:  python3 test_behavior.py
"""
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
TESTSUITE = ROOT / "testsuite"

sys.path.insert(0, str(ROOT))
from rhoella import Bundle, ResolutionError, load_cldr_data


BEHAVIOR_DIR = TESTSUITE / "upstream" / "behavior"
# The plural arm reads the sealed package: attach the fixture copy
# (the same dev/test bytes tools/run_behavior.rb points the loader at).
load_cldr_data(ROOT / "fixtures" / "cldr")

# Suites (or suite paths) deliberately outside the minimal subset:
# * functions_runtime — requires REGISTERED builtins (IDENTITY, NUMBER,
#   CONCAT); rhoella registers none
# * isolating — U+2068/U+2069 placeable isolation
# * bomb — partial render + TooManyPlaceables error shape (rhoella
#   bounds placeables by raising)
# * context — bundle API surface (hasMessage, Overriding errors)
# * values_format — direct attribute-format API variants and the
#   "{???}" crash shape
# * select_expression / literals / primitives — exact-match cases and
#   the CLDR plural-category cases both run: the plural arm is ported
#   and the sealed fixture is attached above.
SKIPPED_SUITES = [
    "functions_runtime",
    "isolating",
    "bomb",
    "context",
    "values_format",
]

# Registered-builtin cases (IDENTITY/CONCAT/NUMBER with a function
# registry) are out of the minimal subset: only the unregistered
# fallback asserts run from the functions suites.
BUILTIN_SKIP_MARKERS = [
    "can be a positional argument",
    "accepts strings",
    "accepts numbers",
    "accepts entities",
    "accepts attributes",
    "accepts variables",
    "accepts function calls",
    "the arity",
]

# fluent-rs's test harness maps a bundle config's named transform to a
# probe: the suite's "example" transform replaces every lowercase 'a'
# with 'A'. The transform applies to text elements only — never to
# string literals, number literals, variables, function results or
# variant keys (the merged run's literal spans gate it).
TRANSFORM_PROBES = {
    "example": lambda text: text.replace("a", "A"),
}


# Upstream divergence: a direct format of a no-value message raises in
# the minimal engine, returns null in fluent.js, and renders "Foo" in
# fluent-rs ("returns the null value").
NULL_VALUE_SKIP_MARKERS = ["returns the null value"]


def skip_assert(path, test_name, assertion):
    if any(name in path for name in SKIPPED_SUITES):
        return True
    if assertion.get("skip"):
        return True
    lowered = test_name.lower()
    markers = BUILTIN_SKIP_MARKERS + NULL_VALUE_SKIP_MARKERS
    return any(marker.lower() in lowered for marker in markers)


def each_leaf(suite, path, config=None):
    """Suites nest (suite → suites → … → resources/tests); the leaves
    carrying tests are yielded with their full suite path and effective
    bundle config (a suite's `bundles` first entry overrides its
    parent's)."""
    path = f"{path}/{suite['name']}"
    merged = dict(config or {})
    bundles = suite.get("bundles") or []
    if bundles:
        merged.update(bundles[0] or {})
    if suite.get("suites"):
        for child in suite["suites"]:
            yield from each_leaf(child, path, merged)
    else:
        yield suite, path, merged


def _inspect(value):
    """Failure lines mirror the Ruby runner's `expected #{x.inspect},
    got #{x.inspect}` shape (strings double-quoted, nil for None)."""
    if value is None:
        return "nil"
    if isinstance(value, str):
        return json.dumps(value)
    return str(value)


def run_behavior():
    passed = 0
    skipped = 0
    failures = []

    for file in sorted(BEHAVIOR_DIR.glob("*.yaml")):
        suite_name = file.stem
        doc = yaml.safe_load(file.read_text(encoding="utf-8"))
        for suite in doc.get("suites") or []:
            for leaf, path, config in each_leaf(suite, suite_name):
                locales = config.get("locales") or ["en-US"]
                for test in leaf.get("tests") or []:
                    # Upstream semantics: each test formats against a
                    # fresh bundle — the suite-level resources plus the
                    # test's own; the fixture's effective bundle config
                    # drives the plural-category locale.
                    bundle = Bundle(locale=locales[0],
                                    transform=TRANSFORM_PROBES.get(config.get("transform")))
                    for resource in ((leaf.get("resources") or [])
                                     + (test.get("resources") or [])):
                        bundle = bundle.add_resource(resource["source"])
                    for assertion in test.get("asserts") or []:
                        assert_path = f"{path}/{test['name']}"
                        if skip_assert(assert_path, test["name"], assertion):
                            skipped += 1
                            continue

                        variables = {
                            str(key): value
                            for key, value in (assertion.get("args") or {}).items()
                        }
                        expected = assertion.get("value")
                        try:
                            actual = bundle.format(
                                assertion["id"], variables,
                                assertion.get("attribute"))
                        except ResolutionError:
                            actual = None
                            raised = True
                        else:
                            raised = False

                        if expected is None:
                            # Error asserts: the minimal engine raises
                            # on no-value and unknown top-level
                            # messages, and falls back to source form
                            # on unknown references (upstream records
                            # Reference errors with the same fallback
                            # output). A raise means the error path
                            # was hit; the rendered fallback is
                            # asserted only when the fixture expects a
                            # value.
                            if assertion.get("errors") and raised:
                                passed += 1
                            else:
                                failures.append(
                                    f"{assert_path}: expected error, engine resolved")
                        elif actual == str(expected):
                            # Numbers coerce to strings: the fixture
                            # integers render identically through
                            # str() on both sides.
                            passed += 1
                        else:
                            failures.append(
                                f"{assert_path}: expected {_inspect(expected)}, "
                                f"got {_inspect(actual)}")

    if failures:
        print("\n".join(failures), file=sys.stderr)
        sys.exit(1)
    print(f"python upstream behavior: {passed} asserts pass, "
          f"{skipped} skipped (out of subset)")


if __name__ == "__main__":
    run_behavior()

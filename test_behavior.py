"""Upstream behavior-conformance runner: executes the fluent-rs
behavior fixtures (testsuite/upstream/behavior/*.yaml) against the
vendored engine.

Port of the Ruby reference runner (rhoella/tools/run_behavior.rb) —
the skip semantics (the ruled ``bomb`` divergence plus the upstream
fixture skip flags, test-level included), the numeric-coercion rule
(actual == expected rendered as a string), the traversal order, the
harness function registry and the construction-error check are
mirrored exactly, so the counts track the reference (175 pass, 4
skipped at the v0.1.19 snapshot: the ruled ``bomb`` divergence plus
three documented upstream skips — RUNTIME-CONTRACT.md,
"Behavior-suite skips").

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
from rhoella import (Bundle, FunctionError, ResolutionError, load_cldr_data)


BEHAVIOR_DIR = TESTSUITE / "upstream" / "behavior"
# The plural arm reads the sealed package: attach the fixture copy
# (the same dev/test bytes tools/run_behavior.rb points the loader at).
load_cldr_data(ROOT / "fixtures" / "cldr")

# The one suite deliberately outside the subset: bomb — partial render
# + TooManyPlaceables error shape (rhoella bounds placeables by
# raising; the ruling is recorded in RUNTIME-CONTRACT.md).
SKIPPED_SUITES = ["bomb"]

# Upstream ``skip: true`` flags rhoella overrides (rhoella/rhoella#444):
# the fixture marks a case where fluent-rs diverges from the canonical
# expectation; the rhoella engine implements the canonical expectation,
# so the case runs and must pass. The two suite-level skip flags in
# patterns.yaml are overridden the same way — the walker reads tests.
SKIP_OVERRIDES = [
    "isolating/Isolating interpolations/isolates interpolated message references",
    "isolating/Isolating interpolations/isolates interpolated date-typed variables",
    "isolating/Isolating interpolations/isolates complex interpolations",
]

# The skip gate (rhoella/rhoella#444): the pinned counts from
# testsuite/upstream/behavior/manifest.json.
EXPECTED_SKIPPED = 4
EXPECTED_PASSED = 175

# The runtime-specific functions the fixtures declare in their bundle
# config (``bundles: [functions: [...]]``), mirroring the Ruby runner's
# HARNESS_FUNCTIONS and fluent-rs's test harness. NUMBER ships in the
# engine's default registry, so a fixture declaring it needs no harness
# entry (and re-registering would record an Overriding error the
# fixture does not expect).
def _concat(*args, **_named):
    return "".join(args)


def _sum(*args, **_named):
    numbers = []
    for arg in args:
        try:
            numbers.append(float(arg.strip()))
        except ValueError as error:
            raise FunctionError("SUM expects numbers") from error
    total = sum(numbers)
    return str(int(total)) if total.is_integer() else str(total)


def _identity(*args, **_named):
    if len(args) != 1:
        raise FunctionError("IDENTITY takes exactly one argument")
    return args[0]


HARNESS_FUNCTIONS = {
    "CONCAT": _concat,
    "SUM": _sum,
    "IDENTITY": _identity,
}


# fluent-rs's test harness maps a bundle config's named transform to a
# probe: the suite's "example" transform replaces every lowercase 'a'
# with 'A'. The transform applies to text elements only — never to
# string literals, number literals, variables, function results or
# variant keys (the merged run's literal spans gate it).
TRANSFORM_PROBES = {
    "example": lambda text: text.replace("a", "A"),
}


def _truthy(value):
    """Ruby truthiness: nil and false are falsy, everything else is
    truthy."""
    return value is not None and value is not False


def skip_assert(path, test_skip, assertion):
    if any(name in path for name in SKIPPED_SUITES):
        return True
    if path in SKIP_OVERRIDES:
        return False
    return _truthy(test_skip) or _truthy(assertion.get("skip"))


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
                for test in leaf.get("tests") or []:
                    test_path = f"{path}/{test['name']}"
                    asserts = test.get("asserts") or []
                    # A test-level skip skips the whole test (the Ruby
                    # runner's upstream class — its construction check
                    # included), unless the skip is overridden.
                    if _truthy(test.get("skip")) and test_path not in SKIP_OVERRIDES:
                        skipped += len(asserts)
                        continue
                    test_config = dict(config)
                    test_bundles = test.get("bundles") or []
                    if test_bundles:
                        test_config.update(test_bundles[0] or {})
                    # Upstream semantics: each test formats against a
                    # fresh bundle — the suite-level resources plus the
                    # test's own; the fixture's effective bundle config
                    # drives the plural-category locale, the isolation
                    # marks, the harness functions and the expected
                    # construction errors.
                    bundle = Bundle(
                        locale=(test_config.get("locales") or ["en-US"])[0],
                        transform=TRANSFORM_PROBES.get(test_config.get("transform")),
                        use_isolating=bool(test_config.get("useIsolating", False)),
                    )
                    for name in test_config.get("functions") or []:
                        # A function the engine already carries is
                        # declared, not registered — re-registering
                        # would record an Overriding error.
                        if name in bundle.functions:
                            continue
                        implementation = HARNESS_FUNCTIONS.get(name)
                        if implementation is None:
                            raise SystemExit(
                                f"no implementation for fixture function {name}")
                        bundle.register(name, implementation)
                    resources = ((leaf.get("resources") or [])
                                 + (test.get("resources") or []))
                    for resource in resources:
                        bundle = bundle.add_resource(resource["source"])

                    # The construction-error list (fluent-rs's bundle
                    # errors): the resource- and bundle-level `errors:`
                    # expectations, compared as a multiset of types. A
                    # checked construction is not an assert.
                    expected_errors = sorted(
                        [error.get("type") or "" for resource in resources
                         for error in (resource.get("errors") or [])]
                        + [error.get("type") or ""
                           for error in (test_config.get("errors") or [])])
                    actual_errors = sorted(error.type for error in bundle.errors)
                    if actual_errors != expected_errors:
                        failures.append(
                            f"{test_path}: expected construction errors "
                            f"{expected_errors}, got {actual_errors}")

                    for assertion in asserts:
                        assert_path = test_path
                        if skip_assert(assert_path, test.get("skip"), assertion):
                            skipped += 1
                            continue

                        # A `missing:` assert checks message presence
                        # through has_message — terms and junk are never
                        # present.
                        if assertion.get("missing") is not None:
                            actual_missing = not bundle.has_message(assertion["id"])
                            if actual_missing == assertion["missing"]:
                                passed += 1
                            else:
                                failures.append(
                                    f"{assert_path}: expected "
                                    f"missing={assertion['missing']}, "
                                    f"got {actual_missing}")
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
    # The skip gate (rhoella/rhoella#444): the pinned counts from
    # testsuite/upstream/behavior/manifest.json.
    if skipped != EXPECTED_SKIPPED:
        print(f"behavior skip gate: {skipped} skipped, expected {EXPECTED_SKIPPED} — "
              "a new skip needs a ruling in RUNTIME-CONTRACT.md (pin in "
              "testsuite/upstream/behavior/manifest.json)", file=sys.stderr)
        sys.exit(1)
    if passed != EXPECTED_PASSED:
        print(f"behavior gate: {passed} asserts pass, expected {EXPECTED_PASSED} "
              "(update the pin with the testsuite manifest when the fixtures change)",
              file=sys.stderr)
        sys.exit(1)
    print(f"python upstream behavior: {passed} asserts pass, "
          f"{skipped} skipped")


if __name__ == "__main__":
    run_behavior()

"""MessageFormat 2 — the official Unicode conformance suite in the Python
engine (rhoella/rhoella#411): testsuite/mf2/*.json, the vendored
rhoella-testsuite v0.1.18 copy of unicode-org/message-format-wg test/tests at
f7de92a0593b (16 files, 462 cases). Every case runs with the suite's own
assertions — ``exp``, ``expParts`` (a subset match) and ``expErrors`` in
order (none when the suite expects none) — through the public API with the
object-handler host contract; the suite's test-only functions
(:test:function, :test:select, :test:format) are host handlers here, never
in the library (the Ruby runner tools/mf2_conformance.rb is the reference
this port follows).

Run from the repository root:  python3 test_mf2_suite.py
"""
import json
from fractions import Fraction
from pathlib import Path

from rhoella import Mf2DataModelError, Mf2SyntaxError, mf2_format, mf2_format_parts, set_cldr_data
from rhoella.mf2 import (
    _FormatError,
    _NumberValue,
    _StringValue,
    _UnknownValue,
    _Value,
    _parse_decimal,
)

ROOT = Path(__file__).resolve().parent
SUITE_DIR = ROOT / "testsuite" / "mf2"
SUITE_COMMIT = "f7de92a0593b2700e57bddc28233f17ea0876549"
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))


# ---- the suite's test-only functions (test/README.md) ----------------------


class TestValue(_Value):
    """The resolved value of :test:function / :test:select / :test:format:
    the numeric Input plus DecimalPlaces / FailsFormat / FailsSelect."""

    type = "test"

    def __init__(self, input, decimal_places, fails_format, fails_select, formattable, selectable):
        super().__init__()
        self.input = input
        self.decimal_places = decimal_places
        self.fails_format = fails_format
        self.fails_select = fails_select
        self._formattable = formattable
        self._selectable = selectable

    def unwrap(self):
        return self.input

    def direction(self):
        return "ltr"

    def selectable(self):
        return self._selectable and not self.fails_select

    def match(self, key, ev):
        return self.input == 1 and (key == "1" or (self.decimal_places == 1 and key == "1.0"))

    def better_than(self, k1, k2, ev):
        return k1 == "1.0"

    def to_s(self, locale=None):
        if self.fails_format:
            raise _FormatError("bad-option", "the test function fails to format")
        if not self._formattable:
            raise _FormatError("not-formattable", ":test:select cannot be formatted")
        sign = "-" if self.input < 0 else ""
        magnitude = abs(self.input)
        whole = int(magnitude)
        text = f"{sign}{whole}"
        if self.decimal_places == 1:
            text += f".{int((magnitude - whole) * 10)}"
        return text

    def parts(self, locale=None):
        return [{"type": "test", "value": self.to_s(locale)}]


class TestFunction:
    """The :test:* handler: resolves its operand and options into a TestValue."""

    def __init__(self, name):
        self.name = name

    def resolve(self, operand, options, ctx):
        input_value = None
        decimal_places = 0
        fails_format = False
        fails_select = False

        if isinstance(operand, TestValue):
            input_value = operand.input
            decimal_places = operand.decimal_places
            fails_format = operand.fails_format
            fails_select = operand.fails_select
        elif isinstance(operand, _NumberValue):
            input_value = operand.unwrap()
        elif isinstance(operand, _StringValue):
            input_value = _parse_decimal(operand.value.strip())
        elif isinstance(operand, _UnknownValue):
            raw = operand.unwrap()
            input_value = Fraction(raw) if isinstance(raw, (int, float)) and not isinstance(raw, bool) else None

        if input_value is None:
            ctx.emit("bad-operand", "the test function requires a numeric operand")
            return ctx.fallback()

        if "decimalPlaces" in options:
            value, _literal = options["decimalPlaces"]
            places = None
            if isinstance(value, str) and value in ("0", "1"):
                places = int(value)
            elif isinstance(value, Fraction) and value.denominator == 1 and value in (0, 1):
                places = int(value)
            elif isinstance(value, int) and not isinstance(value, bool) and value in (0, 1):
                places = value
            if places is None:
                ctx.emit("bad-option", f"invalid decimalPlaces {value!r}")
                return ctx.fallback()
            decimal_places = places

        if "fails" in options:
            value, _literal = options["fails"]
            text = str(value)
            if text == "always":
                fails_format = True
                fails_select = True
            elif text == "format":
                fails_format = True
            elif text == "select":
                fails_select = True
            elif text != "never":
                ctx.emit("bad-option", f"invalid fails {value!r}")

        return TestValue(
            input_value,
            decimal_places,
            fails_format,
            fails_select,
            formattable=self.name != "test:select",
            selectable=self.name != "test:format",
        )


TEST_FUNCTIONS = {
    "test:function": TestFunction("test:function"),
    "test:select": TestFunction("test:select"),
    "test:format": TestFunction("test:format"),
}


# ---- the assertions ---------------------------------------------------------


def subset_match(expected, actual):
    """The suite's part comparison: a subset match on objects (an extra key or
    option in the actual part is allowed) and an exact-length, element-wise
    match on arrays."""
    if isinstance(expected, list):
        return isinstance(actual, list) and len(expected) == len(actual) and all(
            subset_match(e, a) for e, a in zip(expected, actual)
        )
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            key in actual and subset_match(value, actual[key]) for key, value in expected.items()
        )
    return expected == actual


def test_mf2_official_suite():
    manifest = json.loads((SUITE_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["commit"] == SUITE_COMMIT, "the pinned suite commit"

    total = passed = 0
    string_cases = string_pass = 0
    parts_cases = parts_pass = 0
    error_cases = error_pass = 0
    failures = []

    for file in sorted(manifest["files"]):
        data = json.loads((SUITE_DIR / file).read_text(encoding="utf-8"))
        defaults = data.get("defaultTestProperties") or {}
        for test in data["tests"]:
            total += 1
            src = test["src"]
            params = {param["name"]: param["value"] for param in test.get("params") or []}
            locale = test.get("locale") or defaults.get("locale") or "en-US"
            isolation = test.get("bidiIsolation") or defaults.get("bidiIsolation") or "default"
            exp_errors = test["expErrors"] if "expErrors" in test else defaults.get("expErrors")
            expected_errors = [error["type"] for error in (exp_errors or [])]

            errors = []
            out = None
            parse_error = None
            try:
                out = mf2_format(
                    src, params, locale, functions=TEST_FUNCTIONS, errors=errors, bidi_isolation=isolation
                )
            except Mf2DataModelError as exc:
                parse_error = exc.type
            except Mf2SyntaxError:
                parse_error = "syntax-error"
            emitted = [parse_error] if parse_error else [error.type for error in errors]

            case_pass = True
            label = f"{file} {test.get('name', '?')}"

            error_cases += 1
            if emitted == expected_errors:
                error_pass += 1
            else:
                case_pass = False
                failures.append(f"{label}: errors expected {expected_errors}, got {emitted}")

            if "exp" in test:
                string_cases += 1
                if out == test["exp"]:
                    string_pass += 1
                else:
                    case_pass = False
                    actual = out if parse_error is None else f"raise {parse_error}"
                    failures.append(f"{label}: exp {test['exp']!r}, got {actual!r}")

            if "expParts" in test:
                parts_cases += 1
                ok = False
                if parse_error is None:
                    try:
                        parts = mf2_format_parts(
                            src, params, locale, functions=TEST_FUNCTIONS, bidi_isolation=isolation
                        )
                        ok = subset_match(test["expParts"], parts)
                    except Exception:
                        ok = False
                if ok:
                    parts_pass += 1
                else:
                    case_pass = False
                    failures.append(f"{label}: expParts differs")

            if case_pass:
                passed += 1

    for failure in failures[:40]:
        print(f"FAIL {failure}")
    print(
        f"python mf2 suite: {passed}/{total} (string {string_pass}/{string_cases}, "
        f"parts {parts_pass}/{parts_cases}, errors {error_pass}/{error_cases})"
    )
    assert total == 462, "the suite carries 462 cases"
    assert not failures, f"{len(failures)} suite cases failed"


if __name__ == "__main__":
    test_mf2_official_suite()

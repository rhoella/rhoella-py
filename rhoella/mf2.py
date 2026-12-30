"""MessageFormat 2 — the full specification (rhoella/rhoella#269, #405).

MF2 sits BESIDE the Fluent engine: separate entry points, no change to
the Fluent path. This module is the Python port of the Ruby reference
(``reference/ruby/rhoella/mf2.rb``), which is the arbiter: the same
grammar (message.abnf), the same data-model validation, the same default
functions (``:string`` ``:number`` ``:integer`` ``:percent``
``:offset`` ``:currency`` ``:date`` ``:time`` ``:datetime`` + rhoella's
RBNF ``:spellout`` / ``:ordinal``), the same ``.match`` selection, the
same Default Bidi Strategy, the same fallback shapes and the same error
list — replaying the shared oracle (``fixtures/mf2-oracle.json``,
version 2).

Entry points: :func:`mf2_format` (the formatted string, the Default Bidi
Strategy, ``errors=`` collects the recoverable errors) and
:func:`mf2_format_parts` (the structured parts). A malformed message
raises :class:`Mf2SyntaxError`; a well-formed but invalid message raises
:class:`Mf2DataModelError` (its ``type`` is the specification's
hyphenated error name).
"""
from __future__ import annotations

import unicodedata
from fractions import Fraction

from . import Error
from . import cldr as _cldr
from .plural_rules import PluralRules


class Mf2SyntaxError(Error):
    """Raised for a malformed MessageFormat 2 message."""


class Mf2DataModelError(Mf2SyntaxError):
    """A well-formed message that violates the data model; ``type`` is
    the specification's hyphenated error name."""

    def __init__(self, error_type, detail=""):
        self.type = error_type
        super().__init__(f"{error_type}: {detail}" if detail else error_type)


class Mf2Issue:
    """One recoverable error emitted while selecting or formatting."""

    __slots__ = ("type", "message")

    def __init__(self, type, message):
        self.type = type
        self.message = message

    def __repr__(self):
        return f"Mf2Issue({self.type!r}, {self.message!r})"

    def __eq__(self, other):
        return isinstance(other, Mf2Issue) and (self.type, self.message) == (other.type, other.message)


class _FormatError(Exception):
    """A Message Function Error raised while formatting a resolved
    value (the placeholder falls back to ``{source}``)."""

    def __init__(self, type, message):
        super().__init__(message)
        self.type = type
        self.message = message


# ---- the AST ----------------------------------------------------------------

CATCHALL = object()

_IDENT_START = None


def _is_ws(c):
    return c in (" ", "\t", "\r", "\n", "\u3000")


def _is_bidi(cp):
    return cp in (0x061C, 0x200E, 0x200F) or 0x2066 <= cp <= 0x2069


_NAME_START_RANGES = (
    (0x41, 0x5A), (0x61, 0x7A), (0x2B, 0x2B), (0x5F, 0x5F),
    (0xA1, 0x61B), (0x61D, 0x167F), (0x1681, 0x1FFF), (0x200B, 0x200D),
    (0x2010, 0x2027), (0x2030, 0x205E), (0x2060, 0x2065), (0x206A, 0x2FFF),
    (0x3001, 0xD7FF), (0xE000, 0xFDCF), (0xFDF0, 0xFFFD),
    (0x10000, 0x1FFFD), (0x20000, 0x2FFFD), (0x30000, 0x3FFFD),
    (0x40000, 0x4FFFD), (0x50000, 0x5FFFD), (0x60000, 0x6FFFD),
    (0x70000, 0x7FFFD), (0x80000, 0x8FFFD), (0x90000, 0x9FFFD),
    (0xA0000, 0xAFFFD), (0xB0000, 0xBFFFD), (0xC0000, 0xCFFFD),
    (0xD0000, 0xDFFFD), (0xE0000, 0xEFFFD), (0xF0000, 0xFFFFD),
    (0x100000, 0x10FFFD),
)


def _is_name_start(cp):
    for lo, hi in _NAME_START_RANGES:
        if lo <= cp <= hi:
            return True
    return False


def _is_name_char(cp):
    return _is_name_start(cp) or 0x30 <= cp <= 0x39 or cp in (0x2D, 0x2E)


def _is_simple_start(cp):
    if cp == 0:
        return False
    if cp in (0x09, 0x0A, 0x0D, 0x20, 0x2E, 0x3000):
        return False
    if cp in (0x5C, 0x7B, 0x7D):
        return False
    return True


def _is_escape(c):
    return c in ("\\", "{", "|", "}")


def _canonical_key(text):
    return text if text.isascii() else unicodedata.normalize("NFC", text)


def _escape_literal(value):
    return "".join(("\\" + c) if c in ("\\", "|") else c for c in value)


def _fallback_source(expr):
    op = expr.operand
    if expr.fn is not None:
        if op is None:
            return ":" + expr.fn.name
        if op[0] == "variable":
            return "$" + op[1]
        return "|" + _escape_literal(op[1]) + "|"
    if op is None:
        return "�"
    if op[0] == "variable":
        return "$" + op[1]
    return "|" + _escape_literal(op[1]) + "|"


class _Option:
    __slots__ = ("name", "value")

    def __init__(self, name, value):
        self.name = name
        self.value = value      # ("literal", text) | ("variable", name)


class _Function:
    __slots__ = ("name", "options")

    def __init__(self, name, options):
        self.name = name
        self.options = options


class _Expr:
    __slots__ = ("operand", "fn", "attributes")

    def __init__(self, operand, fn, attributes):
        self.operand = operand  # None | ("variable", name) | ("literal", value)
        self.fn = fn            # None | _Function
        self.attributes = attributes


class _Markup:
    __slots__ = ("kind", "name", "options", "attributes")

    def __init__(self, kind, name, options, attributes):
        self.kind = kind        # "open" | "close" | "standalone"
        self.name = name
        self.options = options
        self.attributes = attributes


class _Declaration:
    __slots__ = ("kind", "name", "key", "expr")

    def __init__(self, kind, name, key, expr):
        self.kind = kind        # "input" | "local"
        self.name = name
        self.key = key
        self.expr = expr


class _Variant:
    __slots__ = ("keys", "pattern")

    def __init__(self, keys, pattern):
        self.keys = keys        # list of CATCHALL | str
        self.pattern = pattern


class _Message:
    __slots__ = ("declarations", "pattern", "selectors", "variants")

    def __init__(self, declarations, pattern=None, selectors=None, variants=None):
        self.declarations = declarations
        self.pattern = pattern
        self.selectors = selectors
        self.variants = variants


# ---- the parser -------------------------------------------------------------

class _Parser:
    def __init__(self, source):
        self.s = source
        self.pos = 0

    def parse(self):
        message = self.parse_message()
        self.validate(message)
        return message

    # -- helpers

    def fail(self, message):
        raise Mf2SyntaxError(f"mf2: {message} at {self.pos}")

    def cp(self, i):
        if i >= len(self.s):
            return -1
        return ord(self.s[i])

    def skip_o(self):
        while self.pos < len(self.s):
            c = self.s[self.pos]
            if _is_ws(c) or _is_bidi(ord(c)):
                self.pos += 1
            else:
                break

    def skip_bidi(self):
        while self.pos < len(self.s) and _is_bidi(ord(self.s[self.pos])):
            self.pos += 1

    def skip_s(self):
        save = self.pos
        self.skip_bidi()
        if self.pos < len(self.s) and _is_ws(self.s[self.pos]):
            self.pos += 1
            self.skip_o()
            return True
        self.pos = save
        return False

    def identifier_ahead(self):
        i = self.pos
        while i < len(self.s) and _is_bidi(ord(self.s[i])):
            i += 1
        return i < len(self.s) and _is_name_start(ord(self.s[i]))

    def parse_name(self):
        self.skip_bidi()
        start = self.pos
        if self.pos >= len(self.s) or not _is_name_start(ord(self.s[self.pos])):
            self.fail("expected an identifier")
        self.pos += 1
        while self.pos < len(self.s) and _is_name_char(ord(self.s[self.pos])):
            self.pos += 1
        name = self.s[start:self.pos]
        self.skip_bidi()
        return name

    def parse_identifier(self):
        first = self.parse_name()
        if self.pos < len(self.s) and self.s[self.pos] == ":":
            self.pos += 1
            return first + ":" + self.parse_name()
        return first

    def parse_variable_ref(self):
        if self.pos >= len(self.s) or self.s[self.pos] != "$":
            self.fail("expected $")
        self.pos += 1
        return self.parse_name()

    def parse_quoted_literal(self):
        self.pos += 1
        out = []
        while self.pos < len(self.s):
            c = self.s[self.pos]
            if c == "|":
                self.pos += 1
                return "".join(out)
            if c == "\\":
                nxt = self.s[self.pos + 1] if self.pos + 1 < len(self.s) else ""
                if nxt not in ("\\", "{", "|", "}"):
                    self.fail("invalid escape")
                out.append(nxt)
                self.pos += 2
            elif c == "\0":
                self.fail("NULL in a literal")
            else:
                out.append(c)
                self.pos += 1
        self.fail("unterminated quoted literal")

    def parse_unquoted_literal(self):
        start = self.pos
        while self.pos < len(self.s) and _is_name_char(ord(self.s[self.pos])):
            self.pos += 1
        if self.pos == start:
            self.fail("expected a literal")
        return self.s[start:self.pos]

    def parse_literal_value(self):
        if self.pos < len(self.s) and self.s[self.pos] == "|":
            return self.parse_quoted_literal()
        if self.pos < len(self.s) and _is_name_char(ord(self.s[self.pos])):
            return self.parse_unquoted_literal()
        self.fail("expected a literal")

    def parse_operand(self):
        c = self.s[self.pos] if self.pos < len(self.s) else ""
        if c == "$":
            return ("variable", self.parse_variable_ref())
        if c == "|":
            return ("literal", self.parse_quoted_literal())
        if self.pos < len(self.s) and _is_name_char(ord(c)):
            return ("literal", self.parse_unquoted_literal())
        self.fail("expected a literal or a variable")

    def parse_option_value(self):
        c = self.s[self.pos] if self.pos < len(self.s) else ""
        if c == "$":
            return ("variable", self.parse_variable_ref())
        if c == "|":
            return ("literal", self.parse_quoted_literal())
        if self.pos < len(self.s) and _is_name_char(ord(c)):
            return ("literal", self.parse_unquoted_literal())
        self.fail("expected an option value")

    def parse_option(self):
        name = self.parse_identifier()
        self.skip_o()
        if self.pos >= len(self.s) or self.s[self.pos] != "=":
            self.fail("expected =")
        self.pos += 1
        self.skip_o()
        return _Option(name, self.parse_option_value())

    def parse_function(self):
        if self.pos >= len(self.s) or self.s[self.pos] != ":":
            self.fail("expected :")
        self.pos += 1
        name = self.parse_identifier()
        options = []
        while True:
            save = self.pos
            if self.skip_s() and self.identifier_ahead():
                options.append(self.parse_option())
            else:
                self.pos = save
                break
        return _Function(name, options)

    def parse_attribute(self):
        if self.pos >= len(self.s) or self.s[self.pos] != "@":
            self.fail("expected @")
        self.pos += 1
        name = self.parse_identifier()
        save = self.pos
        self.skip_o()
        if self.pos < len(self.s) and self.s[self.pos] == "=":
            self.pos += 1
            self.skip_o()
            return (name, self.parse_literal_value())
        self.pos = save
        return (name, None)

    def parse_attributes(self):
        attrs = []
        while True:
            save = self.pos
            if not self.skip_s():
                break
            if self.pos < len(self.s) and self.s[self.pos] == "@":
                attrs.append(self.parse_attribute())
            else:
                self.pos = save
                break
        return attrs

    def parse_markup(self, sigil):
        name = self.parse_identifier()
        options = []
        attrs = []
        while True:
            save = self.pos
            if not self.skip_s():
                break
            c = self.s[self.pos] if self.pos < len(self.s) else ""
            if c == "@":
                attrs.append(self.parse_attribute())
            elif self.identifier_ahead():
                options.append(self.parse_option())
            else:
                self.pos = save
                break
        self.skip_o()
        kind = "close" if sigil == "/" else "open"
        if sigil == "#" and self.pos < len(self.s) and self.s[self.pos] == "/":
            self.pos += 1
            kind = "standalone"
        if self.pos >= len(self.s) or self.s[self.pos] != "}":
            self.fail("expected }")
        self.pos += 1
        return _Markup(kind, name, options, attrs)

    def parse_expression(self):
        if self.pos >= len(self.s) or self.s[self.pos] != "{":
            self.fail("expected {")
        self.pos += 1
        self.skip_o()
        c = self.s[self.pos] if self.pos < len(self.s) else ""
        if c in ("#", "/"):
            self.pos += 1
            return ("markup", self.parse_markup(c))
        if c == ":":
            fn = self.parse_function()
            attrs = self.parse_attributes()
            self.skip_o()
            if self.pos >= len(self.s) or self.s[self.pos] != "}":
                self.fail("expected }")
            self.pos += 1
            return ("expr", _Expr(None, fn, attrs))
        operand = self.parse_operand()
        fn = None
        attrs = []
        while True:
            save = self.pos
            if not self.skip_s():
                break
            c = self.s[self.pos] if self.pos < len(self.s) else ""
            if c == ":" and fn is None:
                fn = self.parse_function()
            elif c == "@":
                attrs.append(self.parse_attribute())
            else:
                self.pos = save
                break
        self.skip_o()
        if self.pos >= len(self.s) or self.s[self.pos] != "}":
            self.fail("expected }")
        self.pos += 1
        return ("expr", _Expr(operand, fn, attrs))

    def parse_pattern(self, quoted):
        elements = []
        buf = []
        while self.pos < len(self.s):
            c = self.s[self.pos]
            if c == "\\":
                nxt = self.s[self.pos + 1] if self.pos + 1 < len(self.s) else ""
                if nxt not in ("\\", "{", "|", "}"):
                    self.fail("invalid escape")
                buf.append(nxt)
                self.pos += 2
            elif quoted and self.s.startswith("}}", self.pos):
                self.pos += 2
                if buf:
                    elements.append(("text", "".join(buf)))
                return elements
            elif c == "{":
                if buf:
                    elements.append(("text", "".join(buf)))
                    buf = []
                elements.append(("placeholder", self.parse_expression()))
            elif c == "}":
                self.fail("unexpected }")
            elif c == "\0":
                self.fail("NULL in text")
            else:
                buf.append(c)
                self.pos += 1
        if quoted:
            self.fail("unclosed {{...}} pattern")
        if buf:
            elements.append(("text", "".join(buf)))
        return elements

    def parse_quoted_pattern(self):
        if not self.s.startswith("{{", self.pos):
            self.fail("expected {{")
        self.pos += 2
        return self.parse_pattern(True)

    def parse_input_declaration(self):
        self.pos += 6
        self.skip_o()
        if self.pos >= len(self.s) or self.s[self.pos] != "{":
            self.fail("expected { after .input")
        kind, value = self.parse_expression()
        if kind != "expr" or value.operand is None or value.operand[0] != "variable":
            self.fail(".input requires a variable expression")
        return _Declaration("input", value.operand[1], _canonical_key(value.operand[1]), value)

    def parse_local_declaration(self):
        self.pos += 6
        if not self.skip_s():
            self.fail("expected whitespace after .local")
        name = self.parse_variable_ref()
        self.skip_o()
        if self.pos >= len(self.s) or self.s[self.pos] != "=":
            self.fail("expected = after the local variable")
        self.pos += 1
        self.skip_o()
        if self.pos >= len(self.s) or self.s[self.pos] != "{":
            self.fail("expected { after =")
        kind, value = self.parse_expression()
        if kind != "expr":
            self.fail("expected an expression")
        return _Declaration("local", name, _canonical_key(name), value)

    def parse_variant(self):
        keys = []
        while True:
            c = self.s[self.pos] if self.pos < len(self.s) else ""
            if c == "*":
                self.pos += 1
                keys.append(CATCHALL)
            elif c == "|":
                keys.append(self.parse_quoted_literal())
            elif self.pos < len(self.s) and _is_name_char(ord(c)):
                keys.append(self.parse_unquoted_literal())
            else:
                self.fail("expected a variant key")
            save = self.pos
            if not self.skip_s():
                self.pos = save
                break
            nxt = self.s[self.pos] if self.pos < len(self.s) else ""
            if not (nxt in ("*", "|") or (nxt and _is_name_char(ord(nxt)))):
                self.pos = save
                break
        self.skip_o()
        pattern = self.parse_quoted_pattern()
        return _Variant(keys, pattern)

    def parse_matcher(self):
        self.pos += 6
        selectors = []
        while True:
            save = self.pos
            if not self.skip_s():
                self.pos = save
                break
            if self.pos < len(self.s) and self.s[self.pos] == "$":
                selectors.append(self.parse_variable_ref())
            else:
                self.pos = save
                break
        if not selectors:
            self.fail(".match requires a selector")
        if not self.skip_s():
            self.fail("expected a variant")
        variants = [self.parse_variant()]
        while True:
            self.skip_o()
            if self.pos >= len(self.s):
                break
            variants.append(self.parse_variant())
        return selectors, variants

    def complex_ahead(self):
        return (self.s.startswith("{{", self.pos) or self.s.startswith(".input", self.pos)
                or self.s.startswith(".local", self.pos) or self.s.startswith(".match", self.pos))

    def parse_simple(self):
        i = self.pos
        while i < len(self.s) and (_is_ws(self.s[i]) or _is_bidi(ord(self.s[i]))):
            i += 1
        if i >= len(self.s):
            text = self.s
            return _Message([], pattern=[("text", text)] if text else [])
        c = self.s[i]
        if c == "{":
            valid = True
        elif c == "\\":
            nxt = self.s[i + 1] if i + 1 < len(self.s) else ""
            valid = nxt in ("\\", "{", "|", "}")
        else:
            valid = _is_simple_start(ord(c))
        if not valid:
            self.fail("invalid start of message")
        self.pos = 0
        return _Message([], pattern=self.parse_pattern(False))

    def parse_complex(self):
        declarations = []
        while True:
            if self.s.startswith(".input", self.pos):
                declarations.append(self.parse_input_declaration())
            elif self.s.startswith(".local", self.pos):
                declarations.append(self.parse_local_declaration())
            else:
                break
            self.skip_o()
        pattern = None
        selectors = None
        variants = None
        if self.s.startswith("{{", self.pos):
            pattern = self.parse_quoted_pattern()
        elif self.s.startswith(".match", self.pos):
            selectors, variants = self.parse_matcher()
        else:
            self.fail("expected {{...}} or .match")
        self.skip_o()
        if self.pos < len(self.s):
            self.fail("unexpected trailing content")
        return _Message(declarations, pattern=pattern, selectors=selectors, variants=variants)

    def parse_message(self):
        save = self.pos
        self.skip_o()
        if self.complex_ahead():
            return self.parse_complex()
        self.pos = save
        return self.parse_simple()

    # ---- the data model (errors.md)

    def validate(self, message):
        declared = set()
        annotated = set()
        seen_refs = set()

        for decl in message.declarations:
            key = decl.key
            if key in declared or key in seen_refs:
                raise Mf2DataModelError("duplicate-declaration",
                                        f"variable ${decl.name} is declared more than once")
            declared.add(key)
            expr = decl.expr
            if expr.fn is not None or (decl.kind == "local" and expr.operand is not None
                                       and expr.operand[0] == "variable"
                                       and _canonical_key(expr.operand[1]) in annotated):
                annotated.add(key)
            self.check_option_names(expr)
            own = set()
            if decl.kind == "local" and expr.operand is not None and expr.operand[0] == "variable":
                own.add(_canonical_key(expr.operand[1]))
            if expr.fn is not None:
                for option in expr.fn.options:
                    if option.value[0] == "variable":
                        own.add(_canonical_key(option.value[1]))
            if key in own:
                raise Mf2DataModelError("duplicate-declaration",
                                        f"variable ${decl.name} refers to itself in its declaration")
            seen_refs |= own

        if message.selectors is None:
            self.check_pattern_options(message.pattern)
            return
        for selector in message.selectors:
            if _canonical_key(selector) not in annotated:
                raise Mf2DataModelError("missing-selector-annotation",
                                        f"selector ${selector} has no function annotation")
        seen_variants = set()
        fallback = False
        for variant in message.variants:
            if len(variant.keys) != len(message.selectors):
                raise Mf2DataModelError("variant-key-mismatch", "variant key count differs from the selector count")
            key_list = tuple("*" if k is CATCHALL else "|" + _canonical_key(k) for k in variant.keys)
            if key_list in seen_variants:
                raise Mf2DataModelError("duplicate-variant", "two variants share the same keys")
            seen_variants.add(key_list)
            if all(k is CATCHALL for k in variant.keys):
                fallback = True
            self.check_pattern_options(variant.pattern)
        if not fallback:
            raise Mf2DataModelError("missing-fallback-variant", "no variant has only catch-all keys")

    def check_option_names(self, node):
        if isinstance(node, _Expr):
            options = node.fn.options if node.fn is not None else None
        else:
            options = node.options
        if options is None:
            return
        names = [o.name for o in options]
        if len(set(names)) != len(names):
            raise Mf2DataModelError("duplicate-option-name", "an option name is used twice")

    def check_pattern_options(self, pattern):
        for element in pattern:
            if element[0] == "placeholder":
                kind, value = element[1]
                if kind == "expr":
                    self.check_option_names(value)
                else:
                    self.check_option_names(value)


# ---- number formatting ------------------------------------------------------

ROUNDING_MODES = ("ceil", "floor", "expand", "trunc", "halfCeil", "halfFloor", "halfExpand", "halfTrunc", "halfEven")
ROUNDING_INCREMENTS = (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000)

_SIGN_DISPLAY = {"auto": "auto", "always": "always", "exceptZero": "except_zero", "negative": "negative", "never": "never"}
_USE_GROUPING = {"auto": "auto", "always": "always", "never": "never", "min2": "min2", "true": "always", "false": "never"}
_TRAILING_ZERO = {"auto": "auto", "stripIfInteger": "strip_if_integer"}
_ROUNDING_PRIORITY = {"auto": "auto", "morePrecision": "more_precision", "lessPrecision": "less_precision"}
_CURRENCY_SIGN = {"standard": "standard", "accounting": "accounting"}
_CURRENCY_DISPLAY = {"symbol": "symbol", "narrowSymbol": "narrow_symbol", "name": "name", "code": "code", "never": "never"}


def _locale_data(locale):
    data = {
        "decimal": ".", "group": ",", "plus": "+", "minus": "-", "percent": "%",
        "decimal_pattern": "#,##0.###", "percent_pattern": "#,##0%", "currency_pattern": "¤#,##0.00",
        "group_size": 3, "min_grouping": 1, "locale": locale,
    }
    try:
        record = _cldr.number_format(locale)
    except Error:
        record = None
    if record is None:
        try:
            record = _cldr.number_format("en-US")
        except Error:
            record = None
    if not record:
        return data
    symbols = record.get("symbols") or {}
    data["decimal"] = symbols.get("decimal", data["decimal"])
    data["group"] = symbols.get("group", data["group"])
    data["plus"] = symbols.get("plusSign", data["plus"])
    data["minus"] = symbols.get("minusSign", data["minus"])
    data["percent"] = symbols.get("percentSign", data["percent"])
    patterns = record.get("patterns") or {}
    data["decimal_pattern"] = patterns.get("decimal", data["decimal_pattern"])
    data["percent_pattern"] = patterns.get("percent", data["percent_pattern"])
    data["currency_pattern"] = patterns.get("currency", data["currency_pattern"])
    grouping = record.get("grouping") or {}
    if grouping.get("primary"):
        data["group_size"] = int(grouping["primary"])
    minimum = record.get("minimum_grouping_digits")
    try:
        m = int(minimum)
        if m > 0:
            data["min_grouping"] = m
    except (TypeError, ValueError):
        pass
    return data


def _round_rational(x, mode, negative):
    fl = x.numerator // x.denominator
    if x == fl:
        return fl
    if mode == "trunc":
        return fl
    if mode == "expand":
        return fl + 1
    if mode == "ceil":
        return fl if negative else fl + 1
    if mode == "floor":
        return fl + 1 if negative else fl
    frac = x - fl
    half = Fraction(1, 2)
    if frac < half:
        return fl
    if frac > half:
        return fl + 1
    if mode == "halfTrunc":
        return fl
    if mode == "halfEven":
        return fl if fl % 2 == 0 else fl + 1
    if mode == "halfCeil":
        return fl if negative else fl + 1
    if mode == "halfFloor":
        return fl + 1 if negative else fl
    return fl + 1


def _round_fraction(mag, max_frac, min_frac, mode, negative, increment):
    max_frac = max(0, min(100, max_frac))
    min_frac = max(0, min(max_frac, min_frac))
    if mag == 0:
        return "0", "0" * min_frac
    inc = increment or 1
    scale = 10 ** max_frac
    scaled = mag * scale
    if inc == 1:
        n = _round_rational(scaled, mode, negative)
    else:
        n = _round_rational(scaled / inc, mode, negative) * inc
    int_part = n // scale
    frac_part = n % scale
    int_str = str(int_part)
    frac_str = "" if max_frac == 0 else str(frac_part).rjust(max_frac, "0")
    frac_str = frac_str.rstrip("0")
    if len(frac_str) < min_frac:
        frac_str = frac_str.ljust(min_frac, "0")
    return int_str, frac_str


def _exponent_of(mag):
    e = 0
    if mag >= 1:
        while mag >= 10 ** (e + 1):
            e += 1
    else:
        while mag < 10 ** e:
            e -= 1
    return e


def _round_significant(mag, max_sig, min_sig, mode, negative):
    if mag == 0:
        return "0", ""
    e = _exponent_of(mag)
    scale = max_sig - 1 - e
    scaled = mag * (10 ** scale) if scale >= 0 else mag / (10 ** -scale)
    n = _round_rational(scaled, mode, negative)
    if n >= 10 ** max_sig:
        n //= 10
        e += 1
    digits = str(n)
    if len(digits) < min_sig:
        digits = digits.ljust(min_sig, "0")
    exp10 = e - (len(digits) - 1)
    if exp10 >= 0:
        return digits + "0" * exp10, ""
    if -exp10 >= len(digits):
        return "0", "0" * (-exp10 - len(digits)) + digits
    return digits[: len(digits) + exp10], digits[len(digits) + exp10:]


def _precision_of(digits):
    return len((digits[0] + digits[1]).lstrip("0").rstrip("0"))


def _digits_for(mag, options, style, negative):
    mode = options.get("rounding_mode", "half_expand")
    priority = options.get("rounding_priority", "auto")
    default_min = 0
    default_max = 0 if style == "percent" else 3
    mnsd = options.get("minimum_significant_digits")
    mxsd = options.get("maximum_significant_digits")
    has_sd = mnsd is not None or mxsd is not None

    def fraction_digits():
        lo = options.get("minimum_fraction_digits", default_min)
        hi = max(lo, options.get("maximum_fraction_digits", default_max))
        return _round_fraction(mag, hi, lo, mode, negative, options.get("rounding_increment"))

    def significant_digits():
        return _round_significant(mag, mxsd or 21, mnsd or 1, mode, negative)

    if priority == "auto":
        return significant_digits() if has_sd else fraction_digits()
    sd = significant_digits()
    fd = fraction_digits()
    sd_more = _precision_of(sd) >= _precision_of(fd)
    if priority == "more_precision":
        return sd if sd_more else fd
    return fd if sd_more else sd


def _plain_digits(value, options, locale):
    """The display value's rounded digits (for :percent already ×100)."""
    style = options.get("style", "decimal")
    mag = abs(value)
    int_str, frac_str = _digits_for(mag, options, style, value < 0)
    return int_str or "0", frac_str


def _round_value(value, options, locale):
    int_str, frac_str = _plain_digits(value, options, locale)
    r = Fraction(int_str + ("." + frac_str if frac_str else ""))
    return -r if value < 0 else r


def _currency_digits(code):
    try:
        record = _cldr.currency_fraction(code) or {}
        digits = record.get("digits")
        return int(digits) if digits is not None else 2
    except Error:
        return 2


def _currency_marker(options, data):
    code = options.get("currency") or ""
    display = options.get("currency_display", "symbol")
    if display == "never":
        return ""
    if display == "code":
        return code
    if display == "name":
        try:
            return _cldr.currency_name(code, data["locale"]) or code
        except Error:
            return code
    try:
        form = "narrow" if display == "narrow_symbol" else "standard"
        return _cldr.currency_symbol(code, data["locale"], form=form) or code
    except Error:
        return code


def _expand_pattern(sub, style, options, data):
    first = None
    last = None
    for i, c in enumerate(sub):
        if c in "0#.,":
            if first is None:
                first = i
            last = i
    if first is None:
        return "", ""
    prefix = sub[:first]
    suffix = sub[last + 1:]
    if style == "percent":
        prefix = prefix.replace("%", data["percent"])
        suffix = suffix.replace("%", data["percent"])
    elif style == "currency":
        marker = _currency_marker(options, data)
        prefix = prefix.replace("¤", marker)
        suffix = suffix.replace("¤", marker)
    return prefix, suffix


def _pattern_for(style, options, data):
    pat = data["percent_pattern"] if style == "percent" else data["currency_pattern"] if style == "currency" else data["decimal_pattern"]
    parts = pat.split(";", 1)
    pos = _expand_pattern(parts[0], style, options, data)
    neg = _expand_pattern(parts[1], style, options, data) if len(parts) > 1 else None
    return pos, neg


def _group_chunks(int_str, options, data):
    ug = options.get("use_grouping", "auto")
    if ug == "never":
        return [int_str]
    min_group = 1 if ug == "always" else 2 if ug == "min2" else data["min_grouping"]
    size = data["group_size"]
    if size <= 0 or len(int_str) < size + min_group:
        return [int_str]
    chunks = []
    i = len(int_str)
    while i > 0:
        chunks.insert(0, int_str[max(i - size, 0):i])
        i -= size
    return chunks


def _sign_for(negative, zero, options):
    sd = options.get("sign_display", "auto")
    if sd == "always":
        return "minus" if negative else "plus"
    if sd == "except_zero":
        return "minus" if negative else (None if zero else "plus")
    if sd == "never":
        return None
    return "minus" if negative else None


def _append_body(pieces, int_str, frac_str, data, options):
    for i, chunk in enumerate(_group_chunks(int_str, options, data)):
        if i > 0:
            pieces.append(("group", data["group"]))
        pieces.append(("integer", chunk))
    if frac_str:
        pieces.append(("decimal", data["decimal"]))
        pieces.append(("fraction", frac_str))


def _build_pieces(value, options, locale):
    data = _locale_data(locale)
    style = options.get("style", "decimal")
    v = value * 100 if style == "percent" else value
    negative = v < 0
    mag = -v if negative else v
    int_str, frac_str = _digits_for(mag, options, style, negative)
    min_int = options.get("minimum_integer_digits", 1)
    if len(int_str) < min_int:
        int_str = "0" * (min_int - len(int_str)) + int_str
    if options.get("trailing_zero_display") == "strip_if_integer" and frac_str.strip("0") == "":
        frac_str = ""
    zero = int_str.strip("0") == "" and frac_str.strip("0") == ""
    sign = _sign_for(negative, zero, options)
    pos, neg = _pattern_for(style, options, data)
    accounting = style == "currency" and options.get("currency_sign") == "accounting"
    pieces = []
    if accounting and negative:
        pieces.append(("literal", "("))
        if pos[0]:
            pieces.append(("literal", pos[0]))
        _append_body(pieces, int_str, frac_str, data, options)
        if pos[1]:
            pieces.append(("literal", pos[1]))
        pieces.append(("literal", ")"))
        return pieces
    if negative and sign == "minus" and neg is not None:
        if neg[0]:
            pieces.append(("literal", neg[0]))
        _append_body(pieces, int_str, frac_str, data, options)
        if neg[1]:
            pieces.append(("literal", neg[1]))
        return pieces
    if pos[0]:
        pieces.append(("literal", pos[0]))
    if sign == "minus":
        pieces.append(("minusSign", data["minus"]))
    elif sign == "plus":
        pieces.append(("plusSign", data["plus"]))
    _append_body(pieces, int_str, frac_str, data, options)
    if pos[1]:
        pieces.append(("literal", pos[1]))
    return pieces


def _format_number(value, options, locale):
    return "".join(text for _, text in _build_pieces(value, options, locale))


def _number_parts(value, options, locale):
    return [{"type": kind, "value": text} for kind, text in _build_pieces(value, options, locale)]


# ---- date formatting ----------------------------------------------------------

DATE_FIELDS = ("weekday", "day-weekday", "month-day", "month-day-weekday",
               "year-month-day", "year-month-day-weekday")
DATE_LENGTHS = ("long", "medium", "short")
TIME_PRECISIONS = ("hour", "minute", "second")
TIME_ZONE_STYLES = ("long", "short")

_DATE_SKELETONS = {
    "weekday": {"short": "E", "medium": "E", "long": "EEEE"},
    "day-weekday": {"short": "Ed", "medium": "Ed", "long": "EEEEd"},
    "month-day": {"short": "Md", "medium": "MMMd", "long": "MMMMd"},
    "month-day-weekday": {"short": "MEd", "medium": "MMMEd", "long": "MMMMd"},
    "year-month-day": {"short": "yMd", "medium": "yMMMd", "long": "yMMMMd"},
    "year-month-day-weekday": {"short": "yMEd", "medium": "yMMMEd", "long": "yMMMMEEEEd"},
}


def _date_length(options):
    length = options.get("date_length") or "medium"
    return length if length in DATE_LENGTHS else "medium"


def _calendar_symbols(locale):
    try:
        return _cldr.calendar_symbols(locale) or _cldr.calendar_symbols("en-US") or {}
    except Error:
        return {}


def _sym_str(symbols, path, key):
    cur = symbols
    for p in path:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(p)
    if isinstance(cur, dict):
        v = cur.get(key)
        return v if isinstance(v, str) else None
    return None


def _date_pattern(locale, fields, length):
    skeleton = _DATE_SKELETONS.get(fields, _DATE_SKELETONS["year-month-day"]).get(length, "yMMMd")
    try:
        pattern = _cldr.date_skeleton(locale, skeleton)
    except Error:
        pattern = None
    if pattern:
        return pattern
    try:
        pattern = _cldr.date_pattern(locale, kind="date", format=length)
    except Error:
        pattern = None
    return pattern or "yMMMd"


def _weekday_index(c):
    import datetime as _dt
    y, mo, d = c["y"], c["mo"], c["d"]
    try:
        wd = _dt.date(y, mo, d).weekday()   # Monday = 0
    except ValueError:
        wd = 0
    return (wd + 1) % 7                      # Sunday = 0


def _date_field(letter, count, c, symbols):
    if letter == "y":
        return f"{c['y'] % 100:02d}" if count == 2 else str(c["y"])
    if letter == "M":
        if count <= 2:
            return str(c["mo"]).rjust(count, "0")
        width = "wide" if count >= 4 else "abbreviated"
        return (_sym_str(symbols, ["months", "format", width], str(c["mo"]))
                or _sym_str(symbols, ["months", "format", "wide"], str(c["mo"]))
                or str(c["mo"]))
    if letter == "d":
        return f"{c['d']:02d}" if count >= 2 else str(c["d"])
    if letter in ("E", "e", "c"):
        key = ("sun", "mon", "tue", "wed", "thu", "fri", "sat")[_weekday_index(c)]
        return _sym_str(symbols, ["days", "format", "wide" if count >= 4 else "abbreviated"], key) or ""
    if letter == "H":
        return str(c["h"]).rjust(count, "0")
    if letter == "h":
        hour = c["h"] % 12
        hour = 12 if hour == 0 else hour
        return str(hour).rjust(count, "0")
    if letter == "m":
        return str(c["mi"]).rjust(count, "0")
    if letter == "s":
        return str(c["s"]).rjust(count, "0")
    if letter == "a":
        key = "am" if c["h"] < 12 else "pm"
        return (_sym_str(symbols, ["dayPeriods", "format", "wide"], key)
                or _sym_str(symbols, ["dayPeriods", "format", "abbreviated"], key) or "")
    if letter == "G":
        width = "wide" if count >= 4 else "abbreviated"
        return _sym_str(symbols, ["eras", width], "0" if c["y"] < 0 else "1") or ""
    if letter in ("Q", "q"):
        quarter = (c["mo"] - 1) // 3 + 1
        return str(quarter) if count <= 2 else (_sym_str(symbols, ["quarters", "abbreviated"], str(quarter)) or "")
    return ""


def _render_date_pattern(pattern, c, symbols):
    out = []
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "'":
            if i + 1 < len(pattern) and pattern[i + 1] == "'":
                out.append("'")
                i += 2
            else:
                j = pattern.find("'", i + 1)
                if j == -1:
                    j = len(pattern)
                out.append(pattern[i + 1:j])
                i = j + 1
        elif ch.isalpha():
            j = i
            while j < len(pattern) and pattern[j] == ch:
                j += 1
            out.append(_date_field(ch, j - i, c, symbols))
            i = j
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _format_time(c, options, locale, symbols):
    precision = options.get("time_precision") or "minute"
    if precision not in TIME_PRECISIONS:
        precision = "minute"
    hour12 = options.get("hour12")
    if precision == "hour":
        skeleton = "H" if hour12 is False else "h"
    elif precision == "second":
        skeleton = "Hms" if hour12 is False else "hms"
    else:
        skeleton = "Hm" if hour12 is False else "hm"
    try:
        pattern = _cldr.date_skeleton(locale, skeleton)
    except Error:
        pattern = None
    if not pattern:
        try:
            pattern = _cldr.date_pattern(locale, kind="time", format="medium")
        except Error:
            pattern = None
    return _render_date_pattern(pattern or "h:mm a", c, symbols)


def _format_date(c, kind, options, locale):
    symbols = _calendar_symbols(locale)
    length = _date_length(options)
    fields = options.get("date_fields") or "year-month-day"
    if fields not in DATE_FIELDS:
        fields = "year-month-day"
    if kind == "time":
        return _format_time(c, options, locale, symbols)
    if kind == "datetime":
        try:
            separator = _cldr.date_pattern(locale, kind="datetime", format=length)
        except Error:
            separator = None
        separator = separator or "{1}, {0}"
        date = _render_date_pattern(_date_pattern(locale, fields, length), c, symbols)
        time = _format_time(c, options, locale, symbols)
        return separator.replace("{1}", date).replace("{0}", time)
    return _render_date_pattern(_date_pattern(locale, fields, length), c, symbols)


_ISO_DATE = None


def _parse_iso_date(text):
    import re as _re
    m = _re.match(
        r"^(?!0000)(\d{4})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])"
        r"(?:T([01]\d|2[0-3]):([0-5]\d):([0-5]\d)(?:\.\d{1,3})?"
        r"(?:Z|[+-](?:[01]\d|1[0-3]):[0-5]\d|14:00)?)?$", text)
    if not m:
        return None
    return {"y": int(m.group(1)), "mo": int(m.group(2)), "d": int(m.group(3)),
            "h": int(m.group(4)) if m.group(4) else 0,
            "mi": int(m.group(5)) if m.group(5) else 0,
            "s": int(m.group(6)) if m.group(6) else 0}


# ---- resolved values ---------------------------------------------------------

class _Value:
    type = "value"

    def __init__(self, id=None, dir_option=None):
        self.id = id
        self.dir_option = dir_option

    def unwrap(self):
        return None

    def to_s(self, locale=None):
        return ""

    def direction(self):
        return "unknown"

    def effective_direction(self):
        d = self.dir_option
        if d == "ltr":
            return "ltr"
        if d == "rtl":
            return "rtl"
        if d == "auto":
            return "unknown"
        return self.direction()

    def isolate(self):
        return self.dir_option is not None and self.dir_option != "inherit"

    def selectable(self):
        return False

    def match(self, key, ev):
        return False

    def better_than(self, k1, k2, ev):
        return False

    def parts(self, locale=None):
        return [{"type": self.type}]


class _Fallback(_Value):
    type = "fallback"

    def __init__(self, source):
        super().__init__()
        self.source = source

    def to_s(self, locale=None):
        return "{" + self.source + "}"

    def parts(self, locale=None):
        return [{"type": "fallback", "source": self.source}]


class _StringValue(_Value):
    type = "string"

    def __init__(self, value, locale=None):
        super().__init__()
        self.value = value
        self.locale = locale

    def unwrap(self):
        return self.value

    def to_s(self, locale=None):
        return self.value

    def selectable(self):
        return True

    def match(self, key, ev):
        return key == _canonical_key(self.value)

    def parts(self, locale=None):
        part = {"type": "string", "value": self.value, "locale": self.locale or locale}
        if self.dir_option is not None and self.dir_option != "inherit":
            part["dir"] = self.dir_option
        if self.id is not None:
            part["id"] = self.id
        return [part]


class _NumberValue(_Value):
    type = "number"
    KEYWORDS = ("zero", "one", "two", "few", "many", "other")

    def __init__(self, value, options, select_mode=None, select_explicit=False, locale=None):
        super().__init__()
        self.value = value            # Fraction
        self.options = options
        self.select_mode = select_mode
        self.select_explicit = select_explicit
        self.locale = locale

    def unwrap(self):
        return self.value

    def display_value(self):
        return self.value * 100 if self.options.get("style") == "percent" else self.value

    def direction(self):
        return "ltr"

    def selectable(self):
        return self.select_mode is not None

    def to_s(self, locale=None):
        return _format_number(self.value, self.options, locale or self.locale or "en-US")

    def match(self, key, ev):
        if _is_number_literal(key):
            return key == self._exact_serialization()
        if key in self.KEYWORDS:
            return key == self._keyword(ev.locale)
        ev.emit("bad-variant-key", f"key {key!r} is not a valid key for a number selector")
        return False

    def better_than(self, k1, k2, ev):
        return _is_number_literal(k1) and not _is_number_literal(k2)

    def parts(self, locale=None):
        loc = locale or self.locale or "en-US"
        return [{"type": "number", "locale": loc, "parts": _number_parts(self.value, self.options, loc)}]

    def _exact_serialization(self):
        v = self.display_value()
        opts = self.options
        if (v.denominator == 1 and opts.get("minimum_fraction_digits") is None
                and opts.get("minimum_integer_digits") is None
                and opts.get("minimum_significant_digits") is None
                and opts.get("maximum_significant_digits") is None):
            return str(int(v))
        int_str, frac_str = _plain_digits(v, opts, self.locale or "en-US")
        text = int_str if not frac_str else f"{int_str}.{frac_str}"
        return ("-" + text) if v < 0 and not text.startswith("-") else text

    def _keyword(self, locale):
        if self.select_mode is None or self.select_mode == "exact":
            return None
        ptype = "ordinal" if self.select_mode == "ordinal" else "cardinal"
        int_str, frac_str = _plain_digits(self.display_value(), self.options, locale)
        operand = int_str if not frac_str else f"{int_str}.{frac_str}"
        try:
            return PluralRules.category(operand, locale, ptype)
        except Error:
            return None


class _DateValue(_Value):
    type = "datetime"

    def __init__(self, components, kind, options, locale=None):
        super().__init__()
        self.components = components
        self.kind = kind
        self.options = options
        self.locale = locale

    def unwrap(self):
        return self.components

    def to_s(self, locale=None):
        return _format_date(self.components, self.kind, self.options, locale or self.locale or "en-US")

    def parts(self, locale=None):
        return [{"type": "datetime", "value": self.to_s(locale), "locale": locale or self.locale}]


class _UnknownValue(_Value):
    type = "unknown"

    def __init__(self, value):
        super().__init__()
        self.value = value

    def unwrap(self):
        return self.value

    def to_s(self, locale=None):
        return self.value


def _is_number_literal(text):
    import re as _re
    return _re.match(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?$", text) is not None


# The number functions' supported range (rhoella/rhoella#444): the plain
# expansion is bounded — see _parse_decimal.
MAX_PLAIN_DIGITS = 1000
MAX_SCALE = 1000


def _parse_decimal(text):
    """A number-literal as an exact Fraction; None when it does not parse.

    The number functions' supported range (rhoella/rhoella#444) bounds
    the plain expansion — at most 1,000 integer digits and a scale of
    1,000. Beyond it the operand is not a numeric value (the
    bad-operand fallback path) instead of an unbounded expansion: a
    literal like 22200846463E11031248 would otherwise materialise 11
    million digits and hang the formatter.
    """
    import re as _re
    m = _re.match(r"^(-?)([0-9]+)(?:\.([0-9]+))?(?:[eE]([+-]?[0-9]+))?$", text)
    if not m:
        return None
    int_part, frac_part, exp_part = m.group(2), m.group(3) or "", m.group(4)
    if len(int_part) > 1 and int_part.startswith("0"):
        return None
    exp = int(exp_part) if exp_part else 0
    raw_digits = (int_part + frac_part).lstrip("0")
    if not raw_digits:
        return Fraction(0)
    core = raw_digits.rstrip("0")
    scale = exp - len(frac_part) + (len(raw_digits) - len(core))
    if scale < -MAX_SCALE or len(core) + scale > MAX_PLAIN_DIGITS:
        return None
    value = Fraction(int(core)) * (Fraction(10) ** scale)
    return -value if m.group(1) == "-" else value


class _NumOptions(dict):
    """The canonical resolved formatting options (symbol keys)."""


def _digit_size(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, Fraction):
        return int(value) if value.denominator == 1 and value >= 0 else None
    if isinstance(value, str):
        import re as _re
        return int(value) if _re.match(r"^(?:0|[1-9][0-9]?)$", value) else None
    return None


def _to_fraction(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, float):
        return _parse_decimal(repr(value)) or _parse_decimal(str(value))
    if isinstance(value, Fraction):
        return value
    if isinstance(value, str):
        return _parse_decimal(value)
    return None


class _FunctionContext:
    def __init__(self, evaluator, source, expr):
        self.evaluator = evaluator
        self.source = source
        self.expr = expr

    @property
    def locale(self):
        return self.evaluator.locale

    def emit(self, type, message):
        self.evaluator.emit(type, message)

    def fallback(self):
        return _Fallback(self.source)


# ---- the evaluator -----------------------------------------------------------

class _Evaluator:
    def __init__(self, message, locale, params, isolation="default", functions=None):
        self.message = message
        self.locale = locale or "en-US"
        self.isolation = "none" if isolation == "none" else "default"
        self.functions = functions
        self.errors = []
        self.params = {}
        for key, value in (params or {}).items():
            self.params[_canonical_key(str(key))] = value
        self.declarations = {}
        for i, decl in enumerate(message.declarations):
            self.declarations[decl.key] = i
        self.memo = {}
        self.msgdir = self._message_direction() if self.isolation != "none" else "ltr"

    def emit(self, type, message):
        self.errors.append(Mf2Issue(type, message))

    # ---- selection

    def select_pattern(self):
        if self.message.selectors is None:
            return self.message.pattern
        selectors = []
        for sel in self.message.selectors:
            value = self.resolve_variable(sel)
            if value.selectable():
                selectors.append(value)
            else:
                self.emit("bad-selector", f"selector ${sel} cannot be used for selection")
                selectors.append(None)
        best = None
        for variant in self.message.variants:
            if not self._selectors_match(selectors, variant.keys):
                continue
            if best is None or self._selectors_compare(selectors, variant.keys, best.keys):
                best = variant
        return best.pattern if best is not None else []

    def _selectors_match(self, selectors, keys):
        for i, key in enumerate(keys):
            if key is CATCHALL:
                continue
            sel = selectors[i] if i < len(selectors) else None
            if sel is None or not sel.match(_canonical_key(key), self):
                return False
        return True

    def _selectors_compare(self, selectors, keys1, keys2):
        for i, key1 in enumerate(keys1):
            key2 = keys2[i]
            star1 = key1 is CATCHALL
            star2 = key2 is CATCHALL
            if star1 and not star2:
                return False
            if not star1 and star2:
                return True
            if star1:
                continue
            k1 = _canonical_key(key1)
            k2 = _canonical_key(key2)
            if k1 == k2:
                continue
            sel = selectors[i] if i < len(selectors) else None
            return sel.better_than(k1, k2, self) if sel is not None else False
        return False

    # ---- resolution

    def resolve_expression(self, expr):
        if expr.fn is not None:
            operand = None
            if expr.operand is not None:
                operand = self.resolve_variable(expr.operand[1]) if expr.operand[0] == "variable" \
                    else _StringValue(expr.operand[1])
            return self.resolve_function(expr, expr.fn, operand)
        if expr.operand is None:
            return _Fallback("�")
        if expr.operand[0] == "variable":
            return self.resolve_variable(expr.operand[1])
        return _StringValue(expr.operand[1])

    def resolve_variable(self, name):
        key = _canonical_key(name)
        if key in self.memo:
            return self._resourced_fallback(self.memo[key], name)
        if key in self.declarations:
            value = self.resolve_declaration(self.declarations[key])
        elif key in self.params:
            value = self.external_value(self.params[key])
        else:
            self.emit("unresolved-variable", f"variable ${name} is not available")
            value = _Fallback("$" + name)
        self.memo[key] = value
        return self._resourced_fallback(value, name)

    @staticmethod
    def _resourced_fallback(value, name):
        if isinstance(value, _Fallback):
            return _Fallback("$" + name)
        return value

    def external_value(self, raw):
        if isinstance(raw, str):
            return _StringValue(raw)
        if isinstance(raw, bool):
            return _UnknownValue("true" if raw else "false")
        if isinstance(raw, (int, float, Fraction)):
            value = _to_fraction(raw)
            return _NumberValue(value, {"style": "decimal"}, "plural", False, self.locale)
        return _UnknownValue(str(raw))

    def resolve_declaration(self, index):
        decl = self.message.declarations[index]
        if decl.kind == "input":
            if decl.key in self.params:
                operand = self.external_value(self.params[decl.key])
            else:
                self.emit("unresolved-variable", f"variable ${decl.name} is not available")
                operand = _Fallback("$" + decl.name)
            if decl.expr.fn is not None:
                return self.resolve_function(decl.expr, decl.expr.fn, operand)
            return operand
        return self.resolve_expression(decl.expr)

    def find_function(self, name):
        if name in ("string", "number", "integer", "percent", "offset", "currency",
                    "date", "time", "datetime", "spellout", "ordinal"):
            return "builtin"
        if self.functions is not None and name in self.functions:
            return self.functions[name]
        return None

    def resolve_function(self, expr, fn, operand):
        source = _fallback_source(expr)
        handler = self.find_function(fn.name)
        if isinstance(operand, _Fallback) and not (handler == "builtin" and fn.name == "string"):
            if handler is None:
                self.emit("unknown-function", f"unknown function :{fn.name}")
            else:
                self.emit("bad-operand", f"the operand of :{fn.name} is unresolved")
            return _Fallback(source)
        if handler is None:
            self.emit("unknown-function", f"unknown function :{fn.name}")
            return _Fallback(source)
        ctx = _FunctionContext(self, source, expr)
        options = self.resolve_options(fn.options)
        dir_option, id_ = self.extract_u_options(options, markup=False)
        if handler == "builtin":
            result = self.call_builtin(fn.name, operand, options, ctx)
        else:
            result = self.call_host(handler, operand, options, ctx)
        if dir_option is not None:
            result.dir_option = dir_option
        if id_ is not None:
            result.id = id_
        return result

    def resolve_options(self, option_list):
        result = {}
        for opt in option_list:
            if opt.value[0] == "literal":
                result[opt.name] = (opt.value[1], True)
            else:
                value = self.resolve_variable(opt.value[1])
                if isinstance(value, _Fallback):
                    self.emit("bad-option", f"the {opt.name} option is unresolved")
                    continue
                result[opt.name] = (value.unwrap(), False)
        return result

    def extract_u_options(self, options, markup):
        dir_option = None
        id_ = None
        for name in [k for k in options if k.startswith("u:")]:
            value, _literal = options.pop(name)
            if name == "u:dir":
                if markup:
                    self.emit("bad-option", "u:dir is not allowed on markup")
                    continue
                if value in ("ltr", "rtl", "auto", "inherit"):
                    dir_option = value
                else:
                    self.emit("bad-option", f"invalid u:dir value {value!r}")
            elif name == "u:id":
                if isinstance(value, str):
                    id_ = value
                else:
                    self.emit("bad-option", f"invalid u:id value {value!r}")
        return dir_option, id_

    def _invoke_host(self, callable_, operand, options, ctx):
        named = {}
        for name, (value, _literal) in options.items():
            named[name] = value if isinstance(value, str) else _text_of(value)
        named["locale"] = self.locale
        args = [operand.unwrap() if operand is not None else ""]
        try:
            return _StringValue(str(callable_(args, named)), self.locale)
        except Error as exc:
            self.emit("bad-operand", str(exc))
            return ctx.fallback()

    def call_host(self, callable_, operand, options, ctx):
        if hasattr(callable_, "resolve"):
            return callable_.resolve(operand, options, ctx)
        if callable(callable_):
            value = operand.unwrap() if operand is not None else None
            named = {}
            for name, (opt_value, _literal) in options.items():
                named[name] = opt_value
            named["locale"] = self.locale
            try:
                result = callable_(value, **named)
            except Error as exc:
                self.emit("bad-operand", str(exc))
                return ctx.fallback()
            if result is None:
                return ctx.fallback()
            return _StringValue(str(result), self.locale)
        raise TypeError(f"unsupported MF2 function handler: {callable_!r}")

    # ---- formatting

    def format(self):
        pattern = self.select_pattern()
        out = []
        for element in pattern:
            if element[0] == "text":
                out.append(element[1])
                continue
            kind, value = element[1]
            if kind == "markup":
                self.markup_part(value)
                continue
            resolved = self.resolve_expression(value)
            try:
                text = resolved.to_s(self.locale)
            except _FormatError as exc:
                self.emit(exc.type, exc.message)
                resolved = _Fallback(_fallback_source(value))
                text = resolved.to_s(self.locale)
            iso = self.isolation_for(resolved)
            out.append(f"{iso[0]}{text}{iso[1]}" if iso else text)
        return "".join(out)

    def format_parts(self):
        pattern = self.select_pattern()
        out = []
        for element in pattern:
            if element[0] == "text":
                out.append({"type": "text", "value": element[1]})
                continue
            kind, value = element[1]
            if kind == "markup":
                out.append(self.markup_part(value))
                continue
            resolved = self.resolve_expression(value)
            try:
                resolved.to_s(self.locale)
                value_parts = resolved.parts(self.locale)
            except _FormatError as exc:
                self.emit(exc.type, exc.message)
                resolved = _Fallback(_fallback_source(value))
                value_parts = resolved.parts(self.locale)
            iso = self.isolation_for(resolved)
            if iso:
                out.append({"type": "bidiIsolation", "value": iso[0]})
                out.extend(value_parts)
                out.append({"type": "bidiIsolation", "value": iso[1]})
            else:
                out.extend(value_parts)
        return out

    def isolation_for(self, value):
        if self.isolation == "none":
            return None
        direction = value.effective_direction()
        if direction == "ltr" and self.msgdir == "ltr" and not value.isolate():
            return None
        open_ = "\u2066" if direction == "ltr" else "\u2067" if direction == "rtl" else "\u2068"
        return open_, "\u2069"

    def _message_direction(self):
        try:
            layout = _cldr.locale_layout(self.locale)
            if layout is None:
                maximum = _cldr.maximize_locale(self.locale)
                layout = _cldr.locale_layout(maximum) if maximum else None
            if layout and layout.get("character_order") == "right-to-left":
                return "rtl"
        except Error:
            pass
        return "ltr"

    def markup_part(self, markup):
        options = {}
        id_ = None
        for opt in markup.options:
            if opt.value[0] == "literal":
                value, _literal = opt.value[1], True
            else:
                resolved = self.resolve_variable(opt.value[1])
                if isinstance(resolved, _Fallback):
                    self.emit("bad-option", f"the {opt.name} option is unresolved")
                    continue
                value = resolved.unwrap()
            if opt.name == "u:id":
                if isinstance(value, str):
                    id_ = value
                else:
                    self.emit("bad-option", f"invalid u:id value {value!r}")
            elif opt.name == "u:dir":
                self.emit("bad-option", "u:dir is not allowed on markup")
            elif not opt.name.startswith("u:"):
                options[opt.name] = value if isinstance(value, str) else _text_of(value)
        part = {"type": "markup", "kind": markup.kind, "name": markup.name}
        if id_ is not None:
            part["id"] = id_
        if options:
            part["options"] = options
        return part

    # ---- the builtin functions

    def call_builtin(self, name, operand, options, ctx):
        if name == "string":
            return self._builtin_string(operand, ctx)
        if name in ("number", "integer", "percent"):
            return self._builtin_number(operand, options, ctx, name)
        if name == "offset":
            return self._builtin_offset(operand, options, ctx)
        if name == "currency":
            return self._builtin_currency(operand, options, ctx)
        if name in ("date", "time", "datetime"):
            return self._builtin_date(operand, options, ctx, name)
        if name in ("spellout", "ordinal"):
            return self._builtin_spellout(operand, ctx, name == "ordinal")
        return ctx.fallback()

    def _numeric_operand(self, operand, ctx):
        if operand is None:
            ctx.emit("bad-operand", "a numeric operand is required")
            return None
        if isinstance(operand, _NumberValue):
            return operand.unwrap()
        if isinstance(operand, _StringValue):
            value = _parse_decimal(operand.value)
            if value is None:
                ctx.emit("bad-operand", f"{operand.value!r} is not a numeric value")
            return value
        if isinstance(operand, _UnknownValue):
            value = _to_fraction(operand.unwrap())
            if value is None:
                ctx.emit("bad-operand", "a numeric operand is required")
            return value
        ctx.emit("bad-operand", "a numeric operand is required")
        return None

    def _builtin_string(self, operand, ctx):
        if operand is None:
            ctx.emit("bad-operand", ":string requires an operand")
            return ctx.fallback()
        if isinstance(operand, _Fallback):
            return _StringValue("", self.locale)
        if isinstance(operand, _StringValue):
            return _StringValue(operand.value, self.locale)
        if isinstance(operand, _NumberValue):
            value = operand.unwrap()
            text = str(int(value)) if value.denominator == 1 else str(float(value))
            return _StringValue(text, self.locale)
        if isinstance(operand, _DateValue):
            return _StringValue(operand.to_s(self.locale), self.locale)
        return _StringValue(str(operand.unwrap()), self.locale)

    @staticmethod
    def _normalize_number_options(options, ev):
        out = {}

        def bad(name, text):
            ev.emit("bad-option", f"invalid value {text!r} for the {name} option")

        for name, (value, _literal) in options.items():
            text = value if isinstance(value, str) else _text_of(value)
            if name == "signDisplay":
                if text in _SIGN_DISPLAY:
                    out["sign_display"] = _SIGN_DISPLAY[text]
                else:
                    bad(name, text)
            elif name == "useGrouping":
                if text in _USE_GROUPING:
                    out["use_grouping"] = _USE_GROUPING[text]
                else:
                    bad(name, text)
            elif name == "trailingZeroDisplay":
                if text in _TRAILING_ZERO:
                    out["trailing_zero_display"] = _TRAILING_ZERO[text]
                else:
                    bad(name, text)
            elif name == "roundingPriority":
                if text in _ROUNDING_PRIORITY:
                    out["rounding_priority"] = _ROUNDING_PRIORITY[text]
                else:
                    bad(name, text)
            elif name == "roundingMode":
                if text in ROUNDING_MODES:
                    out["rounding_mode"] = text
                else:
                    bad(name, text)
            elif name == "currencySign":
                if text in _CURRENCY_SIGN:
                    out["currency_sign"] = _CURRENCY_SIGN[text]
                else:
                    bad(name, text)
            elif name == "currencyDisplay":
                if text in _CURRENCY_DISPLAY:
                    out["currency_display"] = _CURRENCY_DISPLAY[text]
                else:
                    bad(name, text)
            elif name == "minimumIntegerDigits":
                n = _digit_size(value)
                if n is None:
                    bad(name, text)
                else:
                    out["minimum_integer_digits"] = n
            elif name == "minimumFractionDigits":
                n = _digit_size(value)
                if n is None:
                    bad(name, text)
                else:
                    out["minimum_fraction_digits"] = n
            elif name == "maximumFractionDigits":
                n = _digit_size(value)
                if n is None:
                    bad(name, text)
                else:
                    out["maximum_fraction_digits"] = n
            elif name == "minimumSignificantDigits":
                n = _digit_size(value)
                if n is None:
                    bad(name, text)
                else:
                    out["minimum_significant_digits"] = n
            elif name == "maximumSignificantDigits":
                n = _digit_size(value)
                if n is None:
                    bad(name, text)
                else:
                    out["maximum_significant_digits"] = n
            elif name == "roundingIncrement":
                n = _integer_opt(value)
                if n is not None and n in ROUNDING_INCREMENTS:
                    out["rounding_increment"] = n
                else:
                    bad(name, text)
        return out

    def _operand_number_options(self, operand, kind):
        if not isinstance(operand, _NumberValue):
            return {}
        opts = dict(operand.options)
        opts.pop("style", None)
        if kind == "integer":
            for k in ("minimum_fraction_digits", "maximum_fraction_digits", "minimum_significant_digits"):
                opts.pop(k, None)
        elif kind == "percent":
            for k in ("minimum_integer_digits", "rounding_increment"):
                opts.pop(k, None)
        return opts

    def _builtin_number(self, operand, options, ctx, kind):
        num = self._numeric_operand(operand, ctx)
        if num is None:
            return ctx.fallback()
        operand_num = operand if isinstance(operand, _NumberValue) else None
        selectable = True
        select_mode = "plural"
        select_explicit = False
        if kind != "percent" and "select" in options:
            value, literal = options["select"]
            if not literal:
                ctx.emit("bad-option", "the select option must be set by a literal")
                selectable = False
            else:
                text = value if isinstance(value, str) else _text_of(value)
                if text in ("plural", "ordinal", "exact"):
                    select_mode = text
                else:
                    ctx.emit("bad-option", f"invalid select option {text!r}")
                    selectable = False
                select_explicit = True
        if operand_num is not None and operand_num.select_explicit:
            ctx.emit("bad-option", "the select option cannot come from the operand")
            selectable = False
        merged = self._operand_number_options(operand, kind)
        merged.update(self._normalize_number_options(options, self))
        if kind == "percent":
            merged["style"] = "percent"
        value = num
        if kind == "integer":
            merged["style"] = "decimal"
            merged["maximum_fraction_digits"] = 0
            merged["minimum_fraction_digits"] = 0
            value = _round_value(num, merged, self.locale)
        return _NumberValue(value, merged, select_mode if selectable else None,
                            select_explicit and selectable, self.locale)

    def _builtin_offset(self, operand, options, ctx):
        num = self._numeric_operand(operand, ctx)
        if num is None:
            return ctx.fallback()
        add = options.get("add")
        sub = options.get("subtract")
        if add is None and sub is None:
            ctx.emit("bad-option", ":offset requires exactly one of add or subtract")
            return ctx.fallback()
        if add is not None and sub is not None:
            ctx.emit("bad-option", ":offset accepts only one of add or subtract")
            return ctx.fallback()
        choice = add if add is not None else sub
        n = _digit_size(choice[0])
        if n is None:
            ctx.emit("bad-option", f"invalid offset {_text_of(choice[0])!r}")
            return ctx.fallback()
        value = num + n if add is not None else num - n
        return _NumberValue(value, self._operand_number_options(operand, "offset"), "plural", False, self.locale)

    def _builtin_currency(self, operand, options, ctx):
        currency = None
        if "currency" in options:
            raw = options["currency"][0]
            if isinstance(raw, str) and len(raw) == 3 and raw.isalpha() and raw.isascii():
                currency = raw.upper()
            else:
                ctx.emit("bad-option", f"invalid currency {_text_of(raw)!r}")
                return ctx.fallback()
        operand_num = operand if isinstance(operand, _NumberValue) else None
        operand_currency = (operand_num.options.get("currency")
                            if operand_num is not None and operand_num.options.get("style") == "currency" else None)
        if operand_num is not None and operand_currency is not None:
            if currency is not None:
                ctx.emit("bad-option", "the currency option cannot override the operand's currency")
                return ctx.fallback()
            currency = operand_currency
            num = operand_num.unwrap()
        else:
            num = self._numeric_operand(operand, ctx)
            if num is None:
                return ctx.fallback()
            if currency is None:
                ctx.emit("bad-operand", "a numeric operand needs the currency option")
                return ctx.fallback()
        merged = self._operand_number_options(operand, "currency")
        merged.update(self._normalize_number_options(options, self))
        digits = _currency_digits(currency)
        if "fractionDigits" in options:
            fd = options["fractionDigits"][0]
            if fd != "auto":
                n = _digit_size(fd)
                if n is not None:
                    digits = n
                else:
                    ctx.emit("bad-option", f"invalid fractionDigits {_text_of(fd)!r}")
        merged["minimum_fraction_digits"] = digits
        merged["maximum_fraction_digits"] = digits
        merged["style"] = "currency"
        merged["currency"] = currency
        return _NumberValue(num, merged, None, False, self.locale)

    def _builtin_date(self, operand, options, ctx, kind):
        components = None
        inherited = None
        if isinstance(operand, _DateValue):
            components = operand.components
            inherited = dict(operand.options)
        elif isinstance(operand, _StringValue):
            components = _parse_iso_date(operand.value)
            if components is None:
                ctx.emit("bad-operand", f"{operand.value!r} is not a date/time literal")
        else:
            ctx.emit("bad-operand", "a date/time operand is required")
        if components is None:
            return ctx.fallback()
        opts = inherited or {}
        self._date_options_into(kind, options, opts, ctx)
        return _DateValue(components, kind, opts, self.locale)

    def _date_options_into(self, kind, options, opts, ctx):
        allowed = {
            "date": ("fields", "length", "timeZone", "calendar"),
            "time": ("precision", "timeZoneStyle", "hour12", "timeZone", "calendar"),
            "datetime": ("dateFields", "dateLength", "timePrecision", "timeZoneStyle", "hour12", "timeZone", "calendar"),
        }[kind]
        for name, (value, literal) in options.items():
            if name not in allowed:
                continue
            if name == "timeZone":
                opts["time_zone"] = _text_of(value)
            elif name == "calendar":
                opts["calendar"] = _text_of(value)
            elif name == "hour12":
                if isinstance(value, bool):
                    opts["hour12"] = value
                elif value in ("true", "false"):
                    opts["hour12"] = value == "true"
                else:
                    ctx.emit("bad-option", f"invalid hour12 {_text_of(value)!r}")
            elif not literal:
                ctx.emit("bad-option", f"the {name} option must be set by a literal")
            else:
                text = _text_of(value)
                if name in ("fields", "dateFields"):
                    valid, key = text in DATE_FIELDS, "date_fields"
                elif name in ("length", "dateLength"):
                    valid, key = text in DATE_LENGTHS, "date_length"
                elif name in ("precision", "timePrecision"):
                    valid, key = text in TIME_PRECISIONS, "time_precision"
                elif name == "timeZoneStyle":
                    valid, key = text in TIME_ZONE_STYLES, "time_zone_style"
                else:
                    continue
                if not valid:
                    ctx.emit("bad-option", f"invalid {name} option {text!r}")
                    continue
                opts[key] = text

    def _builtin_spellout(self, operand, ctx, is_ordinal):
        num = self._numeric_operand(operand, ctx)
        if num is None:
            return ctx.fallback()
        if num.denominator != 1:
            ctx.emit("bad-operand", f":{'ordinal' if is_ordinal else 'spellout'} expects an integer operand")
            return ctx.fallback()
        try:
            if is_ordinal:
                text = _cldr.ordinal(int(num), locale=self.locale)
            else:
                text = _cldr.spellout(int(num), locale=self.locale)
        except (Error, ValueError) as exc:
            ctx.emit("bad-operand", str(exc))
            return ctx.fallback()
        return _StringValue(text, self.locale)


def _text_of(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Fraction):
        if value.denominator == 1:
            return str(int(value))
        # plain decimal for a fraction
        return str(float(value))
    return str(value)


def _integer_opt(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, Fraction):
        return int(value) if value.denominator == 1 else None
    if isinstance(value, str):
        import re as _re
        return int(value) if _re.match(r"^[0-9]+$", value) else None
    return None


# ---- the public entry points -------------------------------------------------

def mf2_format(source, params=None, locale="en-US", functions=None, errors=None,
               bidi_isolation="default"):
    """Format a MessageFormat 2 message (the Default Bidi Strategy is the
    default; ``bidi_isolation="none"`` disables the marks). ``errors=``
    collects the recoverable :class:`Mf2Issue` values. Raises
    :class:`Mf2SyntaxError` (malformed) or :class:`Mf2DataModelError`
    (invalid; its ``type`` is the specification's error name)."""
    message = _Parser(source).parse()
    evaluator = _Evaluator(message, locale, params, bidi_isolation, functions)
    out = evaluator.format()
    if errors is not None:
        errors.extend(evaluator.errors)
    return out


def mf2_format_parts(source, params=None, locale="en-US", functions=None, errors=None,
                     bidi_isolation="default"):
    """Format a MessageFormat 2 message to its structured parts."""
    message = _Parser(source).parse()
    evaluator = _Evaluator(message, locale, params, bidi_isolation, functions)
    out = evaluator.format_parts()
    if errors is not None:
        errors.extend(evaluator.errors)
    return out

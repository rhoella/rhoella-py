"""rhoella: minimal Fluent (FTL) engine for Metanorma (Python port).

Conformance contract: testsuite/ in the repository root — the Ruby
reference (reference/ruby/rhoella.rb) is the arbiter that generated
the expected resolutions and the upstream classification manifest.

Supported syntax (the Fluent subset Metanorma needs):
* messages ``id = pattern`` (ids ``[A-Za-z][A-Za-z0-9_-]*``, terms with
  a leading ``-``) and message attributes ``.attr = pattern`` on
  indented lines inside the block
* multiline patterns: continuation lines indented relative to the id
  line; the common indent is stripped and lines join with ``\\n`` — and
  while the pattern has unbalanced braces, any line at all continues
  the block (a placeable stays open across unindented lines)
* placeables per the Fluent grammar: ``{ $var }`` (variables are never
  callable), message references ``{ id }``, member references
  ``{ id.attr }``, term references ``{ -term }`` and
  ``{ -term(key: $v) }``, term member references ``{ -term.attr }``,
  function references ``{ FN(args) }`` (the callee must be uppercase
  and must carry parentheses — any other callee-with-parens shape is
  junk), string literals ``{"text"}``, number literals ``{1.5}``, and
  selectors over any of these expressions with exact string matching
  and a mandatory default arm. Placeable interiors skip newlines: a
  placeable may span lines.
* escapes in string literals: ``\\"``, ``\\\\``, ``\\uXXXX`` (four hex
  digits) and ``\\UXXXXXX`` (six hex digits); text has no escape
  sequences — a backslash is a literal character

Parser v3 semantics (spec-shaped line machine with junk recovery):
line terminators are CR, LF and CRLF. A message block is its id line
plus the lines that follow it: indented lines, blank lines and — while
the pattern has unbalanced braces — any line at all. An indented
``.attr =`` line opens an attribute section. The block ends at a
comment or an id line; an unindented, brace-balanced line ends the
block and is junk outside any message. Junk is consumed silently and
parsing continues; entries whose joined pattern fails to parse are
dropped. String literals decode as UTF-16 code units — a surrogate
pair may straddle two adjacent string literals, and lone surrogates
decode to U+FFFD.

Fluent semantics preserved (per the upstream resolution fixtures): a
missing variable renders as ``{$name}``; a reference to an unknown
message or attribute renders as its own literal ``{id}`` /
``{id.attr}``; unknown functions render as ``{FN()}`` (name only, per
upstream); term parameters bind WITHOUT the outer variables (only
call arguments are visible inside a term); cyclic references fall
back to their source form and resolution continues; the number of
placeable resolutions per format is bounded.

Public introspection: ``references()`` (also on every ``Message``)
lists the message and term ids a pattern references — the static
analysis strict hosts walk against their catalog;
``parse_with_junk()`` returns the messages alongside the junk entries
the line machine dropped.
"""
from __future__ import annotations

import datetime as _datetime
import json as _json
import os as _os
from fractions import Fraction

try:
    from . import _native as _NATIVE
except ImportError:
    _NATIVE = None

_NATIVE_READY = False


def _native_active() -> bool:
    return (_NATIVE is not None and _NATIVE_READY
            and _os.environ.get("RHOELLA_ENGINE", "rust") != "ruby")


def _native_call(function, *args):
    try:
        return function(*args)
    except RuntimeError as error:
        raise _native_error(str(error)) from None


def _native_error(text: str) -> Error:
    """The native core's error text is its Display form, "Kind: message"
    (rhoella-rs#38 wave). Map the kind to the matching class and carry
    the BARE message — the text is contract (rhoella-testsuite v0.1.14
    pins it), byte-identical with the pure path. The doubled prefix the
    PyO3 binding used to build ("Kind: Kind: message") is gone."""
    kind, sep, message = text.partition(": ")
    if not sep:
        return ResolutionError(text)
    cls = globals().get(kind)
    if cls is None:
        # The rule class lives in its module (a lazy import keeps the
        # package's load order).
        from . import rbnf as _rbnf

        cls = getattr(_rbnf, kind, None)
    if not (isinstance(cls, type) and issubclass(cls, Error)):
        return ResolutionError(text)
    return cls(message)

import re

from ._inspect import inspect as _inspect
from dataclasses import dataclass, field


class Error(Exception):
    pass


class ParseError(Error):
    pass


class ResolutionError(Error):
    pass


class FunctionError(Error):
    """Raised by a registered function when its arguments are invalid
    (wrong arity, non-numeric input). The formatter renders the
    function-name fallback ``FN()`` (no braces — upstream's
    argument-error shape, distinct from the ``{FN()}`` unknown-function
    fallback); any other exception propagates, because it is a bug in
    the callable."""


@dataclass
class Message:
    id: str
    pattern: list | None  # None = an attributes-only message (NoValue)
    attributes: dict = field(default_factory=dict)

    def references(self) -> list[str]:
        """Static analysis: the message and term ids the value pattern
        references (attributes excluded) — see rhoella.references."""
        return references(self.pattern)


def references(pattern: list | None) -> list[str]:
    """Static analysis: the message and term ids this pattern
    references (message ids bare, term ids with their leading dash,
    member attributes stripped), including selectors. Strict hosts
    walk this against their catalog to fail loudly on unknown
    references — the engine itself renders unknown references softly,
    per the upstream fallback fixtures. Variables and function names
    are not references; duplicates collapse, first appearance wins."""
    refs: list[str] = []

    def walk(elements: list) -> None:
        for element in elements:
            tag = element[0]
            if tag in ("message_ref", "message_attr", "term_ref", "term_attr"):
                if element[1] not in refs:
                    refs.append(element[1])
            elif tag == "select":
                _, selector, variants, default = element
                walk([selector])
                for _, arm in variants:
                    walk(arm)
                walk(default)

    walk(pattern or [])
    return refs


# AST elements:
# ("text", str) | ("units", [int]) | ("var", name) |
# ("message_ref", id) | ("message_attr", id, attr) |
# ("term_ref", id, args) | ("term_attr", id, attr, args) |
# ("func_ref", name, args) |
# ("select", selector_element, [(key, pattern)], default_pattern)
# with args = {"named": {name: element}, "positional": [element]}.
ID_LINE = re.compile(r"\A(-?[A-Za-z][A-Za-z0-9_-]*)[ \t]*=[ \t]?(.*)\Z")
ATTR_LINE = re.compile(r"\A\.([A-Za-z][A-Za-z0-9_-]*)[ \t]*=[ \t]?(.*)\Z")
COMMENT = re.compile(r"\A#{1,3}")
UPPERCASE = re.compile(r"[A-Z][A-Z0-9_-]*\Z")
IDENT = re.compile(r"[A-Za-z-][A-Za-z0-9_-]*")
NAMED_ARG = re.compile(r"([A-Za-z][A-Za-z0-9_-]*)[ \t]*:[ \t]*")
NUMBER = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")
HEX4 = re.compile(r"[0-9A-Fa-f]{4}\Z")
HEX6 = re.compile(r"[0-9A-Fa-f]{6}\Z")
BLANK_CHARS = " \t\n\x0b\x0c\r\x00"
# The engine's module-level `list()` function shadows the builtin —
# the variable renderer needs the type before that.
_LIST_TYPE = list

_NUMBER_SHAPE = re.compile(r"\A(-?)(\d+)(?:\.(\d+))?\Z")
_NUMBER_VALUE = re.compile(r"\A-?\d+(\.\d+)?\Z")
_INTEGER_VALUE = re.compile(r"\A-?\d+\Z")
_GROUPING = re.compile(r"(\d)(?=(\d{3})+$)")


# ---------------------------------------------------------------------------
# The default function registry a Bundle starts with: the ISO-style set
# the fleet needs first (the reference's Rhoella::Functions). Registration
# is explicit — a Bundle's registry is the ONLY source of function
# behavior (the resolver has no hard-coded builtins), and an unregistered
# name keeps the ``{FN()}`` fallback. Hosts add their own with
# Bundle.register.
# ---------------------------------------------------------------------------

def _digits(option) -> int | None:
    text = str(option) if option is not None else ""
    return int(text) if _INTEGER_VALUE.match(text) else None


def _expects_number(function_name: str, value) -> None:
    if not _NUMBER_VALUE.match(str(value).strip()):
        raise FunctionError(f"{function_name} expects a number, got {_inspect(value)}")


def _integer(function_name: str, value) -> int:
    text = str(value).strip()
    if not _INTEGER_VALUE.match(text):
        raise FunctionError(f"expects an integer, got {_inspect(value)}")
    return int(text, 10)


# The Fluent NUMBER option tables (rhoella/rhoella#441) — the reference's
# Rhoella::Functions::NUMBER_* maps. Insertion order is the error
# message's "(expected one of: …)" order.
_NUMBER_SIGNS = {"auto": "auto", "always": "always", "never": "never",
                 "exceptZero": "except_zero"}
_NUMBER_NOTATIONS = {"standard": "standard", "scientific": "scientific",
                     "engineering": "engineering", "compact": "compact"}
_NUMBER_COMPACT_DISPLAYS = {"short": "short", "long": "long"}
_NUMBER_STYLES = {"decimal": "decimal", "percent": "percent",
                  "currency": "currency", "unit": "unit"}
_NUMBER_CURRENCY_DISPLAYS = {"symbol": "symbol", "narrowSymbol": "narrow_symbol",
                             "code": "code", "name": "name"}
_NUMBER_UNIT_DISPLAYS = {"short": "short", "long": "long", "narrow": "narrow"}
_NUMBER_USE_GROUPING = {"auto": "auto", "always": "always", "true": "always",
                        "never": "never", "false": "never", "min2": "min2"}


def _number_option(opts, name, mapping, default):
    raw = opts.get(name)
    if raw is None:
        return default
    value = mapping.get(str(raw))
    if value is not None:
        return value
    raise FunctionError(
        f"NUMBER option {name} does not accept {_inspect(raw)} "
        f"(expected one of: {', '.join(mapping.keys())})")


def _number_digit_option(opts, name):
    raw = opts.get(name)
    if raw is None:
        return None
    text = str(raw).strip()
    if re.fullmatch(r"[0-9]+", text):
        return int(text, 10)
    raise FunctionError(
        f"NUMBER option {name} expects a non-negative integer, got {_inspect(raw)}")


def _number_options(opts):
    style = _number_option(opts, "style", _NUMBER_STYLES, "decimal")
    currency = None
    unit = None
    if style == "currency":
        raw_value = opts.get("currency")
        raw = "" if raw_value is None else str(raw_value)
        if not re.fullmatch(r"[A-Za-z]{3}", raw):
            raise FunctionError(
                "NUMBER style currency needs the currency option "
                f"(a 3-letter ISO 4217 code), got {_inspect(raw_value)}")
        currency = raw.upper()
    if style == "unit":
        raw_value = opts.get("unit")
        raw = "" if raw_value is None else str(raw_value)
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]*", raw):
            raise FunctionError(
                "NUMBER style unit needs the unit option "
                f"(a CLDR unit identifier), got {_inspect(raw_value)}")
        unit = raw
    return {
        "style": style,
        "notation": _number_option(opts, "notation", _NUMBER_NOTATIONS, "standard"),
        "compact_display": _number_option(opts, "compactDisplay",
                                          _NUMBER_COMPACT_DISPLAYS, "short"),
        "sign_display": _number_option(opts, "signDisplay", _NUMBER_SIGNS, "auto"),
        "use_grouping": _number_option(opts, "useGrouping", _NUMBER_USE_GROUPING, "auto"),
        "currency": currency,
        "currency_display": _number_option(opts, "currencyDisplay",
                                           _NUMBER_CURRENCY_DISPLAYS, "symbol"),
        "unit": unit,
        "unit_display": _number_option(opts, "unitDisplay", _NUMBER_UNIT_DISPLAYS, "short"),
        "numbering_system": opts.get("numberingSystem"),
        "locale": opts.get("locale"),
        "minimum_integer_digits": _number_digit_option(opts, "minimumIntegerDigits"),
        "minimum_fraction_digits": _number_digit_option(opts, "minimumFractionDigits"),
        "maximum_fraction_digits": _number_digit_option(opts, "maximumFractionDigits"),
        "minimum_significant_digits": _number_digit_option(opts, "minimumSignificantDigits"),
        "maximum_significant_digits": _number_digit_option(opts, "maximumSignificantDigits"),
    }


def _number_data(locale, options):
    """The formatting data for a NUMBER call: the static en-US defaults
    when no option needs the sealed package (the rhoella-cldr#1 law:
    without `locale:` the package is never touched), otherwise the
    package's number-symbol record (the numbering system's record when
    numberingSystem is named, with its digit table) plus the locale's
    scientific pattern. A locale the package lacks raises CldrError."""
    needs_package = (locale is not None
                     or options.get("style") in ("currency", "unit")
                     or options.get("notation") == "compact"
                     or options.get("numbering_system") is not None)
    if not needs_package:
        return _number_format.STATIC_EN_DATA

    loc = locale if locale is not None else "en-US"
    base = None
    if locale is not None:
        base = Cldr.number_symbols(locale)
        if base is None:
            raise CldrError(
                f"no baked number symbols for locale {_inspect(locale)} "
                f"(package carries: {', '.join(Cldr.locales())})")
    digits = None
    ns = options.get("numbering_system")
    if ns is not None:
        system = Cldr.numbering_system(str(ns))
        if not (system and system.get("type") == "numeric" and system.get("digits")):
            raise FunctionError(
                f"NUMBER numberingSystem {_inspect(ns)} is not a numeric "
                "numbering system the package carries")
        record = Cldr.number_symbols_for(loc, str(ns)) or base or Cldr.number_symbols("en-US")
        digits = system["digits"]
    else:
        record = base or Cldr.number_symbols("en-US")
    symbols = record.get("symbols") or {}
    decimal_pattern = record.get("decimal_pattern") or "#,##0.###"
    try:
        min_grouping = int(record.get("minimum_grouping_digits") or 0)
    except (TypeError, ValueError):
        min_grouping = 0
    patterns = Cldr.number_patterns(loc) or {}
    return {
        "decimal": symbols.get("decimal") or ".",
        "group": symbols.get("group") or ",",
        "plus": symbols.get("plusSign") or "+",
        "minus": symbols.get("minusSign") or "-",
        "percent": symbols.get("percentSign") or "%",
        "decimal_pattern": decimal_pattern,
        "percent_pattern": record.get("percent_pattern") or "#,##0%",
        "currency_pattern": record.get("currency_pattern") or "¤#,##0.00",
        "group_size": _number_format.primary_group_size(decimal_pattern),
        "min_grouping": min_grouping if min_grouping > 0 else 1,
        "locale": loc,
        "digits": digits,
        "scientific_pattern": patterns.get("scientific_pattern") or "#E0",
    }


def number_function(value, **opts) -> str:
    """NUMBER: fluent NUMBER semantics over decimal-string math (the
    value is an exact Fraction — no Float precision artifacts) with the
    Intl option subset Fluent carries (rhoella/rhoella#441):

      locale, minimumIntegerDigits, minimumFractionDigits,
      maximumFractionDigits, useGrouping (auto / always / min2 /
      never, plus the legacy "true"/"false"), signDisplay (auto /
      always / never / exceptZero), notation (standard / scientific /
      engineering / compact), compactDisplay (short / long), style
      (decimal / percent / currency / unit), currency + currencyDisplay
      (symbol / narrowSymbol / code / name), unit + unitDisplay (short /
      long / narrow), minimumSignificantDigits /
      maximumSignificantDigits, numberingSystem.

    Unknown option NAMES are ignored (Fluent's contract); a bad value
    for a known option raises FunctionError (the NUMBER() fallback), as
    does a non-numeric value. ``locale:`` looks the symbols up in the
    sealed package and an unknown locale raises CldrError; without
    ``locale:`` (and without a data-driven option) the package is never
    touched. The formatting engine is rhoella.numberfmt.fluent_format;
    a currency or unit the package does not carry is a loud CldrError."""
    match = _NUMBER_SHAPE.match(str(value).strip())
    if match is None:
        raise FunctionError(f"NUMBER expects a number, got {_inspect(value)}")
    options = _number_options(opts)
    data = _number_data(opts.get("locale"), options)
    digits = match.group(2) + (f".{match.group(3)}" if match.group(3) else "")
    rational = Fraction(digits)
    negative_zero = match.group(1) == "-" and rational == 0
    if match.group(1) == "-":
        rational = -rational
    return _number_format.fluent_format(rational, options, data,
                                        negative_zero=negative_zero)


def spellout_function(value, **opts) -> str:
    """SPELLOUT: RBNF-backed number spelling over the sealed CLDR
    package — ``SPELLOUT($n, locale: "ja", ruleset: "spellout-cardinal")``.
    The ruleset defaults to the locale's citation cardinal (the
    artifact's role: spellout-cardinal, or the CLDR-marked citation
    form — masculine/sinokorean where the locale genders them); any
    other baked ruleset name is addressable. Invalid number arguments
    raise FunctionError (the ``SPELLOUT()`` fallback, like NUMBER); a
    locale or ruleset the package lacks, or rule syntax the evaluator
    does not implement, raises CldrError — loud, never silently wrong."""
    _expects_number("SPELLOUT", value)
    return Cldr.spellout(_integer("SPELLOUT", value),
                         locale=opts.get("locale", "en-US"),
                         ruleset=opts.get("ruleset", "spellout-cardinal"))


def ordinal_function(value, **opts) -> str:
    """ORDINAL: the spellout-ordinal surface ("1st"→"first", ja
    "第…"), defaulting to the locale's citation ordinal role; per-label
    key overrides flow from catalogs as term attributes."""
    _expects_number("ORDINAL", value)
    return Cldr.ordinal(_integer("ORDINAL", value),
                        locale=opts.get("locale", "en-US"),
                        ruleset=opts.get("ruleset", "spellout-ordinal"))


def list_function(value, **opts) -> str:
    """LIST: fluent's list-conjunction builtin over the baked CLDR
    listPatterns — ``LIST($items, conj: "and"/"or"/"unit")`` joins
    already-localized items with the locale's start/middle/end/"2"
    pairs (the host localizes; rhoella only joins). Items arrive as a
    Fluent list variable (rendered ", "-joined — see the formatter) or
    a literal string of the same shape; locales the package lacks fall
    back to the bare ", " join (the plurals fallback law)."""
    items = value.split(", ") if isinstance(value, str) else [
        str(item) for item in value]
    return Cldr.list(items,
                     locale=opts.get("locale", "en-US"),
                     conj=opts.get("conj", "and"),
                     style=opts.get("style", "standard"))


# The Fluent DATETIME option tables (rhoella/rhoella#441) — the
# reference's Rhoella::Functions::DATETIME_* tables.
_DATETIME_STYLES = ("full", "long", "medium", "short")
_DATETIME_COMPONENT_VALUES = {
    "weekday": ("long", "short", "narrow"),
    "era": ("long", "short", "narrow"),
    "year": ("numeric", "2-digit"),
    "month": ("numeric", "2-digit", "long", "short", "narrow"),
    "day": ("numeric", "2-digit"),
    "hour": ("numeric", "2-digit"),
    "minute": ("numeric", "2-digit"),
    "second": ("numeric", "2-digit"),
}
_DATETIME_HOUR_CYCLES = ("h11", "h12", "h23", "h24")
_DATETIME_DAY_PERIODS = ("narrow", "short", "long")
_DATETIME_TIME_ZONE_NAMES = ("short", "long", "shortOffset", "longOffset",
                             "shortGeneric", "longGeneric")
_DATETIME_TIME_ZONES = ("UTC", "Etc/UTC")
_ISO_INSTANT_RE = re.compile(
    r"\A([0-9]{4})-([0-9]{2})-([0-9]{2})"
    r"(?:T([0-9]{2}):([0-9]{2})(?::([0-9]{2})(?:\.([0-9]{1,9}))?)?"
    r"(?:(Z)|([+-])([0-9]{2}):([0-9]{2}))?)?\Z")


def _datetime_function(value, **opts) -> str:
    """DATETIME: fluent's DATETIME builtin (rhoella/rhoella#441) over the
    sealed CLDR date patterns/skeletons and calendar symbols:
    ``DATETIME("2026-12-30", dateStyle: "medium")`` /
    ``DATETIME($ts, year: "numeric", month: "long", day: "numeric")`` /
    ``DATETIME($ts, timeStyle: "short", timeZone: "UTC")``.

    Input: an ISO-8601 date ("YYYY-MM-DD") or date-time
    ("YYYY-MM-DDTHH:MM[:SS[.fff]][Z|±HH:MM]"). An offset converts the
    instant to UTC; a value without an offset is read as UTC (the
    sealed package carries zone names, not transition rules, so UTC is
    the only representable zone — timeZone: accepts "UTC" alone).
    Anything else raises FunctionError (the DATETIME() fallback).

    Options (unknown names ignored; a bad value raises FunctionError):
    locale, dateStyle / timeStyle (full long medium short), weekday /
    era (long short narrow), year (numeric 2-digit), month (numeric
    2-digit long short narrow), day / hour / minute / second (numeric
    2-digit), fractionalSecondDigits (1 2 3; needs second), dayPeriod
    (narrow short long; needs hour), hour12 (true false), hourCycle
    (h11 h12 h23 h24), timeZoneName (short long shortOffset longOffset
    shortGeneric longGeneric; needs a time component), timeZone ("UTC" /
    "Etc/UTC"). dateStyle/timeStyle cannot combine with component
    options; a skeleton the locale's availableFormats does not carry
    (after width normalisation) is a FunctionError. The engine is
    rhoella.datefmt.format_intl."""
    components = _parse_iso_instant(str(value).strip())
    if components is None:
        raise FunctionError(
            f"DATETIME expects an ISO-8601 date or date-time, got {_inspect(value)}")
    options = _datetime_options(opts)
    locale = opts.get("locale")
    if locale is None:
        locale = "en-US"
    if Cldr.calendar_symbols(locale) is None:
        raise CldrError(
            f"no baked calendar symbols for locale {_inspect(locale)} "
            f"(package carries: {', '.join(Cldr.locales())})")
    return _date_format.format_intl(components, options, locale)


def _datetime_enum(opts, name, allowed):
    raw = opts.get(name)
    if raw is None:
        return None
    text = str(raw)
    if text in allowed:
        return text
    raise FunctionError(
        f"DATETIME option {name} does not accept {_inspect(raw)} "
        f"(expected one of: {', '.join(allowed)})")


def _datetime_options(opts):
    options = {}
    date_style = _datetime_enum(opts, "dateStyle", _DATETIME_STYLES)
    time_style = _datetime_enum(opts, "timeStyle", _DATETIME_STYLES)
    for name, allowed in _DATETIME_COMPONENT_VALUES.items():
        value = _datetime_enum(opts, name, allowed)
        if value is not None:
            options[name] = value
    fsd = opts.get("fractionalSecondDigits")
    if fsd is not None:
        if str(fsd) not in ("1", "2", "3"):
            raise FunctionError(
                f"DATETIME option fractionalSecondDigits does not accept {_inspect(fsd)} "
                "(expected one of: 1, 2, 3)")
        options["fractional_second_digits"] = int(str(fsd))
    dp = _datetime_enum(opts, "dayPeriod", _DATETIME_DAY_PERIODS)
    if dp is not None:
        options["day_period"] = dp
    tzn = _datetime_enum(opts, "timeZoneName", _DATETIME_TIME_ZONE_NAMES)
    if tzn is not None:
        options["time_zone_name"] = tzn
    tz = opts.get("timeZone")
    if tz is not None:
        if str(tz) not in _DATETIME_TIME_ZONES:
            raise FunctionError(
                "DATETIME timeZone only supports UTC (the sealed package "
                f"carries no zone transitions), got {_inspect(tz)}")
    h12 = opts.get("hour12")
    if h12 is not None:
        text = str(h12)
        if text in ("true", "1"):
            options["hour_cycle"] = "h12"
        elif text in ("false", "0"):
            options["hour_cycle"] = "h23"
        else:
            raise FunctionError(
                f"DATETIME option hour12 does not accept {_inspect(h12)} (expected true or false)")
    else:
        hc = _datetime_enum(opts, "hourCycle", _DATETIME_HOUR_CYCLES)
        if hc is not None:
            options["hour_cycle"] = hc

    component_names = tuple(_DATETIME_COMPONENT_VALUES.keys()) + (
        "fractionalSecondDigits", "dayPeriod", "hour12", "hourCycle", "timeZoneName")
    component_used = any(name in opts for name in component_names)
    if date_style or time_style:
        if component_used:
            raise FunctionError(
                "DATETIME dateStyle/timeStyle cannot combine with component options")
        if date_style:
            options["date_style"] = date_style
        if time_style:
            options["time_style"] = time_style
        return options

    if options.get("fractional_second_digits") and options.get("second") is None:
        raise FunctionError("DATETIME fractionalSecondDigits needs the second option")
    if options.get("day_period") and options.get("hour") is None:
        raise FunctionError("DATETIME dayPeriod needs the hour option")
    if options.get("time_zone_name") and not (
            options.get("hour") or options.get("minute") or options.get("second")):
        raise FunctionError(
            "DATETIME timeZoneName needs a time component (hour, minute or second)")

    if all(options.get(k) is None for k in (
            "weekday", "era", "year", "month", "day", "hour", "minute", "second")):
        # Intl's default: year, month and day numeric (skeleton "yMd").
        options["year"] = "numeric"
        options["month"] = "numeric"
        options["day"] = "numeric"
    return options


def _parse_iso_instant(text):
    """An ISO-8601 date or date-time as UTC components (an explicit
    offset converts the instant to UTC); None for any other shape."""
    m = _ISO_INSTANT_RE.match(text)
    if m is None:
        return None
    year = int(m.group(1))
    month = int(m.group(2))
    day = int(m.group(3))
    hour = int(m.group(4)) if m.group(4) else 0
    minute = int(m.group(5)) if m.group(5) else 0
    second = int(m.group(6)) if m.group(6) else 0
    if not (year >= 1 and 1 <= month <= 12 and 1 <= day <= _days_in_month(year, month)):
        return None
    if not (hour <= 23 and minute <= 59 and second <= 59):
        return None
    offset = 0
    if m.group(9):
        oh = int(m.group(10))
        om = int(m.group(11))
        if not (oh <= 23 and om <= 59):
            return None
        offset = oh * 3600 + om * 60
        if m.group(9) == "-":
            offset = -offset
    millis = int(m.group(7)[:3].ljust(3, "0")) if m.group(7) else 0
    try:
        instant = (_datetime.datetime(year, month, day, hour, minute, second)
                   - _datetime.timedelta(seconds=offset))
    except (ValueError, OverflowError):
        return None
    return {"y": instant.year, "mo": instant.month, "d": instant.day,
            "h": instant.hour, "mi": instant.minute, "s": instant.second,
            "ms": millis}


def _days_in_month(year, month):
    if month == 2 and year % 4 == 0 and (year % 100 != 0 or year % 400 == 0):
        return 29
    return (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[month - 1]


class Functions:
    """The default registry hash a Bundle starts with."""

    DEFAULT = {
        "NUMBER": number_function,
        "SPELLOUT": spellout_function,
        "ORDINAL": ordinal_function,
        "LIST": list_function,
        "DATETIME": _datetime_function,
    }


def _context(raw: str, pos: int) -> str:
    """The reference's error context: `@raw[[pos - 10, 0].max, 20]` —
    ten characters back from the position, twenty forward — rendered
    the way String#inspect renders it (double-quoted)."""
    start = max(pos - 10, 0)
    return _json.dumps(raw[start:start + 20], ensure_ascii=False)


def _is_blank(line: str) -> bool:
    return not line.strip(BLANK_CHARS)


def _parse_elements(raw: str, pos: int, stop: str | None):
    elements: list = []
    buffer: list[str] = []
    while pos < len(raw):
        if stop == "arm":
            scan = pos
            while scan < len(raw) and raw[scan] in " \t\n":
                scan += 1
            if scan < len(raw) and raw[scan] in "*[}":
                pos = scan
                break
        char = raw[pos]
        if char == "{":
            if buffer:
                elements.append(("text", "".join(buffer)))
                buffer = []
            element, pos = _parse_placeable(raw, pos + 1, stop)
            elements.append(element)
        else:
            # Text carries no escape sequences: a backslash is a
            # literal character.
            buffer.append(char)
            pos += 1
    if buffer:
        elements.append(("text", "".join(buffer)))
    return _merge_adjacent_text(elements), pos


def _merge_adjacent_text(elements):
    """Adjacent literal text — including two adjacent string literals
    each carrying half of a UTF-16 surrogate pair — concatenates.
    Code units accumulate across the run and decode once at the
    boundary, so the straddling pair recombines.

    The run records which segments came from string literals
    ([char_start, char_len, literal] triples in decoded-char space — a
    pair straddling a text↔literal boundary belongs to the span it
    starts in): the bundle transform applies to text spans only, never
    to the literal ones."""
    merged: list = []
    units: list[int] | None = None
    spans: list | None = None

    def flush():
        nonlocal units, spans
        if units is None:
            return
        decoded, mapping = _decode_units_with_map(units)
        if spans is None or (len(spans) == 1 and not spans[0][2]):
            merged.append(("text", decoded))
        elif len(spans) == 1 and spans[0][2]:
            merged.append(("text", decoded, [[0, len(decoded), True]]))
        else:
            char_spans = []
            for u_start, u_len, literal in spans:
                d_start = mapping[u_start]
                d_end = mapping[u_start + u_len - 1] + 1
                char_spans.append([d_start, d_end - d_start, literal])
            merged.append(("text", decoded, char_spans))
        units = None
        spans = None

    for element in elements:
        if element[0] == "text":
            # A zero-length element contributes no units and no span —
            # its span arithmetic has no index (rhoella/rhoella#264: an
            # empty string literal `{ "" }` beside text).
            if not element[1]:
                continue
            if units is None:
                units = []
                spans = []
            start = len(units)
            units.extend(ord(c) for c in element[1])
            spans.append([start, len(units) - start, False])
        elif element[0] == "units":
            if not element[1]:
                continue
            if units is None:
                units = []
                spans = []
            start = len(units)
            units.extend(element[1])
            spans.append([start, len(element[1]), True])
        else:
            flush()
            merged.append(element)
    flush()
    return merged


def _decode_units_with_map(units: list[int]) -> tuple[str, list[int]]:
    out: list[str] = []
    mapping: list[int] = []
    i = 0
    while i < len(units):
        code = units[i]
        if 0xD800 <= code <= 0xDBFF and i + 1 < len(units) and \
                0xDC00 <= units[i + 1] <= 0xDFFF:
            out.append(chr(0x10000 + ((code - 0xD800) << 10) +
                           (units[i + 1] - 0xDC00)))
            mapping += [len(out) - 1, len(out) - 1]
            i += 2
        elif 0xD800 <= code <= 0xDFFF or code > 0x10FFFF:
            # Lone surrogates and out-of-range code points decode to
            # U+FFFD (a raw \U escape can exceed the Unicode range).
            out.append("\ufffd")
            mapping.append(len(out) - 1)
            i += 1
        else:
            out.append(chr(code))
            mapping.append(len(out) - 1)
            i += 1
    return "".join(out), mapping


def _decode_units(units: list[int]) -> str:
    out: list[str] = []
    i = 0
    while i < len(units):
        code = units[i]
        if 0xD800 <= code <= 0xDBFF and i + 1 < len(units) and \
                0xDC00 <= units[i + 1] <= 0xDFFF:
            out.append(chr(0x10000 + ((code - 0xD800) << 10) +
                           (units[i + 1] - 0xDC00)))
            i += 2
        elif 0xD800 <= code <= 0xDFFF or code > 0x10FFFF:
            # Lone surrogates and out-of-range code points decode to
            # U+FFFD (a raw \U escape can exceed the Unicode range).
            out.append("�")
            i += 1
        else:
            out.append(chr(code))
            i += 1
    return "".join(out)


def _skip_placeable_spaces(raw, pos):
    while pos < len(raw) and raw[pos] in " \t\n":
        pos += 1
    return pos


def _parse_placeable(raw: str, pos: int, stop: str | None):
    pos = _skip_placeable_spaces(raw, pos)
    if pos < len(raw) and raw[pos] == "{":
        # Placeables nest: { { "Foo" } }.
        inner, pos = _parse_placeable(raw, pos + 1, stop)
        pos = _skip_placeable_spaces(raw, pos)
        if pos >= len(raw) or raw[pos] != "}":
            raise ParseError(f"expected \"}}\" at {_context(raw, pos)}")
        return inner, pos + 1
    if pos < len(raw) and raw[pos] == '"':
        element, pos = _parse_string_literal(raw, pos, skip_close=True)
        pos = _skip_placeable_spaces(raw, pos)
        if raw[pos:pos + 2] == "->":
            return _parse_select(raw, pos + 2, element, stop)
        if pos >= len(raw) or raw[pos] != "}":
            raise ParseError(f"expected \"}}\" at {_context(raw, pos)}")
        return element, pos + 1
    if pos < len(raw) and raw[pos] in "0123456789-":
        number = NUMBER.match(raw, pos)
        if number:
            element = ("text", number.group(0))
            pos = _skip_placeable_spaces(raw, number.end())
            if raw[pos:pos + 2] == "->":
                return _parse_select(raw, pos + 2, element, stop)
            if pos >= len(raw) or raw[pos] != "}":
                raise ParseError(f"expected \"}}\" at {_context(raw, pos)}")
            return element, pos + 1
    if pos < len(raw) and raw[pos] == "$":
        pos += 1
        match = IDENT.match(raw, pos)
        if not match:
            raise ParseError(f"identifier expected at {_context(raw, pos)}")
        name = match.group(0)
        pos = _skip_placeable_spaces(raw, match.end())
        if raw[pos:pos + 2] == "->":
            return _parse_select(raw, pos + 2, ("var", name), stop)
        if pos >= len(raw) or raw[pos] != "}":
            raise ParseError(f"expected \"}}\" at {_context(raw, pos)}")
        return ("var", name), pos + 1
    match = IDENT.match(raw, pos)
    if match:
        return _parse_reference(raw, match.end(), match.group(0), stop)
    raise ParseError(f"unsupported placeable at {_context(raw, pos)}")


def _parse_reference(raw: str, pos: int, name: str, stop: str | None):
    """Reference expressions: message ``{ id }``, member ``{ id.attr }``,
    term ``{ -term }`` / ``{ -term.attr }`` (attributes only as
    selectors), functions ``{ FN(...) }`` (uppercase callee; any other
    callee-with-parens shape is junk per the grammar), with optional
    call arguments on terms and functions."""
    attribute = None
    if pos < len(raw) and raw[pos] == ".":
        pos += 1
        match = IDENT.match(raw, pos)
        if not match:
            raise ParseError(f"identifier expected at {_context(raw, pos)}")
        attribute = match.group(0)
        pos = match.end()
    pos = _skip_placeable_spaces(raw, pos)
    has_call = pos < len(raw) and raw[pos] == "("
    if name.startswith("-"):
        # Term attributes may carry call arguments (upstream:
        # {-ship.gender(style: "chicago") -> ...}); term values may
        # not be selectors.
        if has_call:
            args, pos = _parse_call_arguments(raw, pos)
        else:
            args = None
        pos = _skip_placeable_spaces(raw, pos)
        if raw[pos:pos + 2] == "->":
            if not attribute:
                raise ParseError("term value may not be a selector")
            return _parse_select(raw, pos + 2,
                                 ("term_attr", name, attribute, args), stop)
        if pos >= len(raw) or raw[pos] != "}":
            raise ParseError(f"expected \"}}\" at {_context(raw, pos)}")
        element = (("term_attr", name, attribute, args) if attribute
                   else ("term_ref", name, args))
        return element, pos + 1
    if UPPERCASE.match(name):
        if not has_call:
            raise ParseError("function reference requires call arguments")
        args, pos = _parse_call_arguments(raw, pos)
        pos = _skip_placeable_spaces(raw, pos)
        if raw[pos:pos + 2] == "->":
            return _parse_select(raw, pos + 2, ("func_ref", name, args), stop)
        if pos >= len(raw) or raw[pos] != "}":
            raise ParseError(f"expected \"}}\" at {_context(raw, pos)}")
        return ("func_ref", name, args), pos + 1
    # Message callees are junk per the grammar.
    if has_call:
        raise ParseError("message is not callable")
    pos = _skip_placeable_spaces(raw, pos)
    if raw[pos:pos + 2] == "->":
        element = (("message_attr", name, attribute) if attribute
                   else ("message_ref", name))
        return _parse_select(raw, pos + 2, element, stop)
    if pos >= len(raw) or raw[pos] != "}":
        raise ParseError(f"expected \"}}\" at {_context(raw, pos)}")
    element = (("message_attr", name, attribute) if attribute
               else ("message_ref", name))
    return element, pos + 1


def _parse_call_arguments(raw: str, pos: int):
    """CallArguments := "(" (positional | named)* ")" — returns
    ({"named": {...}, "positional": [...]}, pos)."""
    if pos >= len(raw) or raw[pos] != "(":
        raise ParseError(f"expected \"(\" at {_context(raw, pos)}")
    pos += 1
    named: dict = {}
    positional: list = []
    while True:
        pos = _skip_placeable_spaces(raw, pos)
        if pos < len(raw) and raw[pos] == ")":
            break
        match = NAMED_ARG.match(raw, pos)
        if match:
            pos = match.end()
            value, pos = _parse_arg_expression(raw, pos)
            named[match.group(1)] = value
        else:
            value, pos = _parse_arg_expression(raw, pos)
            positional.append(value)
        pos = _skip_placeable_spaces(raw, pos)
        if pos < len(raw) and raw[pos] == ",":
            pos += 1
        elif pos >= len(raw) or raw[pos] != ")":
            raise ParseError(
                f"expected , or ) in call arguments at {_context(raw, pos)}")
    return {"named": named, "positional": positional}, pos + 1


def _parse_arg_expression(raw: str, pos: int):
    """Argument values: string/number literals, variables, references,
    member references and nested function calls — parsed to the same
    element shape as placeables."""
    pos = _skip_placeable_spaces(raw, pos)
    if pos < len(raw) and raw[pos] == '"':
        return _parse_string_literal(raw, pos, skip_close=True)
    if pos < len(raw) and raw[pos] in "0123456789-":
        number = NUMBER.match(raw, pos)
        if number:
            return ("text", number.group(0)), number.end()
    if pos < len(raw) and raw[pos] == "$":
        pos += 1
        match = IDENT.match(raw, pos)
        if not match:
            raise ParseError(f"identifier expected at {_context(raw, pos)}")
        return ("var", match.group(0)), match.end()
    match = IDENT.match(raw, pos)
    if match:
        name = match.group(0)
        pos = match.end()
        # Function calls nest in arguments ({ IDENTITY(IDENTITY(1)) });
        # member references resolve ({ IDENTITY(foo.attr) }); a
        # lowercase callee with parentheses stays junk via the caller.
        if UPPERCASE.match(name) and pos < len(raw) and raw[pos] == "(":
            args, pos = _parse_call_arguments(raw, pos)
            return ("func_ref", name, args), pos
        if pos < len(raw) and raw[pos] == ".":
            pos += 1
            attr = IDENT.match(raw, pos)
            if not attr:
                raise ParseError(f"identifier expected at {_context(raw, pos)}")
            return ("message_attr", name, attr.group(0)), attr.end()
        return ("message_ref", name), pos
    raise ParseError(f"unsupported argument at {_context(raw, pos)}")


def _parse_string_literal(raw: str, pos: int, skip_close: bool):
    """String literals decode as UTF-16 code units — a surrogate pair
    may straddle two adjacent literals, so the literal keeps its units
    and adjacent text merges after. Escapes: \\" \\\\ \\uXXXX and
    \\UXXXXXX (six hex digits)."""
    pos += 1  # opening quote
    units: list[int] = []
    while True:
        if pos >= len(raw):
            raise ParseError("unterminated string literal")
        char = raw[pos]
        if char == '"':
            pos += 1
            break
        if char == "\\":
            esc = raw[pos + 1] if pos + 1 < len(raw) else ""
            if esc == "u":
                hexdigits = raw[pos + 2:pos + 6]
                if not HEX4.match(hexdigits):
                    raise ParseError("bad unicode escape")
                units.append(int(hexdigits, 16))
                pos += 6
            elif esc == "U":
                hexdigits = raw[pos + 2:pos + 8]
                if not HEX6.match(hexdigits):
                    raise ParseError("bad unicode escape")
                units.append(int(hexdigits, 16))
                pos += 8
            elif esc and esc in "{}\\\"":
                units.append(ord(esc))
                pos += 2
            else:
                raise ParseError("bad escape in string literal")
        else:
            units.append(ord(char))
            pos += 1
    pos = _skip_placeable_spaces(raw, pos)
    if not skip_close:
        if pos >= len(raw) or raw[pos] != "}":
            raise ParseError(f"expected \"}}\" at {_context(raw, pos)}")
        pos += 1
    return ("units", units), pos


def _parse_select(raw: str, pos: int, selector, stop):
    """SelectExpression := expression "->" variants; the default arm is
    mandatory. Variant keys are matched as raw strings."""
    variants: list = []
    default = None
    while True:
        pos = _skip_placeable_spaces(raw, pos)
        default_arm = pos < len(raw) and raw[pos] == "*"
        if default_arm:
            pos += 1
        if pos >= len(raw) or raw[pos] != "[":
            raise ParseError(f"selector arm expected at {_context(raw, pos)}")
        close = raw.find("]", pos + 1)
        if close < 0:
            raise ParseError("unclosed arm key")
        key = raw[pos + 1:close].strip()
        pos = _skip_placeable_spaces(raw, close + 1)
        elements, pos = _parse_elements(raw, pos, "arm")
        variants.append((key, elements))
        if default_arm:
            default = elements
        pos = _skip_placeable_spaces(raw, pos)
        if pos < len(raw) and raw[pos] == "}":
            pos += 1
            break
    if default is None:
        raise ParseError("selector without default arm")
    return ("select", selector, variants, default), pos


@dataclass
class _Block:
    id: str
    line: str = ""  # the raw id line, for junk-entry metadata
    value: list[str] = field(default_factory=list)
    attrs: dict[str, list[str]] = field(default_factory=dict)
    current: str | None = None  # None = the message value

    def section(self) -> list[str]:
        return self.value if self.current is None else self.attrs[self.current]


def _unbalanced(block: _Block) -> bool:
    raw = "\n".join(
        [*block.value, *[line for lines in block.attrs.values() for line in lines]])
    open_count = 0
    in_string = False
    for ch in raw:
        if in_string:
            if ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch == "{":
            open_count += 1
        elif ch == "}":
            open_count -= 1
    return open_count > 0


def _parse_section(lines: list[str]) -> list:
    indents = []
    for line in lines:
        if line == "":
            continue
        match = re.match(r"[ \t]+", line)
        indents.append(len(match.group()) if match else 0)
    prefix = min(indents) if indents else 0
    stripped = [line[prefix:] for line in lines]
    while len(stripped) > 1 and _is_blank(stripped[0]):
        stripped.pop(0)
    elements, _ = _parse_elements("\n".join(stripped), 0, None)
    return elements


def _build(block: _Block, errors: list) -> Message | None:
    """A block closes into a Message; junk (a value that fails to parse)
    drops the entry, a broken ATTRIBUTE drops just that attribute
    (upstream handles partial messages), and the degenerate shapes
    upstream rejects are kept but recorded. An attributes-only message
    has no value (upstream NoValue)."""
    try:
        pattern = _parse_section(block.value)
    except Error:
        errors.append(BundleError("Parser", f"broken value on {block.id}"))
        return None
    if all(_is_blank(line) for line in block.value):
        pattern = None
    attributes = {}
    for name, lines in block.attrs.items():
        try:
            attributes[name] = _parse_section(lines)
        except Error:
            errors.append(
                BundleError("Parser", f"broken attribute .{name} on {block.id}"))
    if pattern is None and not attributes:
        errors.append(BundleError("Parser", f"no value on {block.id}"))
    elif any(not elements for elements in attributes.values()):
        errors.append(BundleError("Parser", f"no attribute value on {block.id}"))
    return Message(id=block.id, pattern=pattern, attributes=attributes)


def _block_source(block: _Block) -> str:
    """The block's raw source: the id line, the continuation lines,
    then the attribute lines — the joined order the parser reads."""
    lines = [block.line, *block.value[1:]]
    for attr_lines in block.attrs.values():
        lines.extend(attr_lines)
    return "\n".join(lines)


@dataclass
class JunkEntry:
    """One junk entry: a dropped message block keeps its id and raw
    source; junk consumed outside any message has a null id."""

    id: str | None
    source: str


@dataclass
class BundleError:
    """A construction-error record (the reference's ``Bundle::Error``):
    ``type`` is ``"Parser"`` (junk and degenerate entries, recorded as
    the resource parses) or ``"Overriding"`` (a duplicate message or
    function registration — the first definition wins)."""

    type: str
    desc: str


@dataclass
class ParseResult:
    """parse_with_junk's output: the same messages as parse(), plus
    the junk entries the line machine dropped, in source order (the
    reference drops junk silently; this is the port-side
    introspection of that classification), plus the Parser-class
    construction-error records."""

    messages: list[Message]
    junk: list[JunkEntry]
    errors: list[BundleError]


def parse_with_junk(source: str) -> ParseResult:
    """Parser v3: spec-shaped line machine with junk recovery. Line
    terminators are CR, LF and CRLF; junk is consumed silently and
    parsing continues; entries whose joined pattern fails to parse are
    dropped — and reported in ParseResult.junk."""
    lines = re.split(r"\r\n|\r|\n", source)
    if len(lines) > 1 and lines[-1] == "":
        lines.pop()
    messages: list[Message] = []
    junk: list[JunkEntry] = []
    errors: list[BundleError] = []
    block: _Block | None = None
    junk_run: list[str] | None = None  # consecutive junk lines outside any message

    def flush_junk():
        nonlocal junk_run
        if junk_run is not None:
            source = "\n".join(junk_run)
            junk.append(JunkEntry(id=None, source=source))
            # The construction-error list records every junk line
            # separately, as the reference does (rhoella/rhoella#264 —
            # the fuzz corpus pins it).
            for line in junk_run:
                errors.append(
                    BundleError("Parser", f"junk line {_inspect(line)}"))
            junk_run = None

    def close():
        nonlocal block
        if block is None:
            return
        built = _build(block, errors)
        if built is not None:
            messages.append(built)
        else:
            junk.append(JunkEntry(id=block.id, source=_block_source(block)))
        block = None

    for i, line in enumerate(lines):
        match = ID_LINE.match(line)
        blank = match is None and _is_blank(line)
        if match:
            flush_junk()
            close()
            block = _Block(id=match.group(1), line=line, value=[match.group(2)])
        elif COMMENT.match(line) or blank and block is None:
            flush_junk()
            close()
        elif blank:
            flush_junk()
            if block is None:
                continue
            # Lookahead: the blank line is interior to the block when a
            # later line continues it (indented, or the pattern is
            # still unbalanced); otherwise the message ends here.
            j = i + 1
            while j < len(lines) and lines[j].strip(BLANK_CHARS) == "":
                j += 1
            nxt = lines[j] if j < len(lines) else None
            if nxt is not None and (nxt[:1] in " \t" or _unbalanced(block)):
                block.section().append("")
            else:
                close()
        elif block is not None and line[:1] in " \t" and \
                (attr := ATTR_LINE.match(line.strip())):
            # An indented `.attr = value` line opens an attribute
            # section of the current message.
            block.attrs[attr.group(1)] = [attr.group(2)]
            block.current = attr.group(1)
        elif block is not None and (line[:1] in " \t" or _unbalanced(block)):
            # Continuation: indented lines, and — while the pattern has
            # unbalanced braces — unindented lines too (a placeable
            # stays open across them).
            block.section().append(line)
        elif block is not None:
            # An unindented, brace-balanced line ends the block; the
            # line itself is junk outside any message.
            close()
            (junk_run := junk_run or []).append(line)
        else:
            # Junk outside any message: consumed, parsing continues.
            (junk_run := junk_run or []).append(line)
    close()
    flush_junk()
    return ParseResult(messages=messages, junk=junk, errors=errors)


def parse(source: str) -> list[Message]:
    """Parser v3: spec-shaped line machine with junk recovery. Line
    terminators are CR, LF and CRLF; junk is consumed silently and
    parsing continues; entries whose joined pattern fails to parse are
    dropped."""
    return parse_with_junk(source).messages


def _entry_pattern(entry):
    return entry.pattern if isinstance(entry, Message) else entry[0]


def _entry_attrs(entry):
    return entry.attributes if isinstance(entry, Message) else entry[1]


class _Budget:
    """Budget bounds the number of placeable resolutions per top-level
    format — the fluent-rs TooManyPlaceables defense (bomb.yaml)."""

    LIMIT = 1000

    def __init__(self):
        self.spent = 0

    def spend(self):
        self.spent += 1
        if self.spent > self.LIMIT:
            raise ResolutionError("too many placeables")


_SELECTOR_NUMBER = re.compile(r"\A-?[0-9]+(?:\.[0-9]+)?\Z")


def _selector_plural_category(value: str, locale: str) -> str | None:
    """The CLDR plural category for a numeric selector value (an integer
    or decimal string); None for anything else — a non-numeric selector
    goes straight to the default arm."""
    if not _SELECTOR_NUMBER.match(value):
        return None
    return PluralRules.category(value, locale)


class _Formatter:
    """`messages` maps message ids to Message objects or
    [pattern_elements, {attr => elements}] pairs; `Bundle.format`
    provides its own resources to it, and `rhoella.format` wraps
    ad-hoc catalog values in the same shape."""
    def __init__(self, messages, variables, budget: _Budget | None = None,
                 functions: dict | None = None, locale: str = "en-US",
                 transform=None, use_isolating: bool = False):
        self.messages = messages
        self.vars = dict(variables) if variables else {}
        self.budget = budget if budget is not None else _Budget()
        self.functions = functions if functions is not None else {}
        # The bundle locale: the CLDR plural category source for the
        # numeric SELECT arm (the reference's `locales.first`).
        self.locale = locale
        # The bundle-level transform (fluent-rs's transform option): a
        # callable applied to the pattern's TEXT — never to string
        # literals, number literals, variables, function results or
        # variant keys. A merged run carrying literal segments
        # transforms only its text spans.
        self.transform = transform
        # fluent.js isolation (upstream isolating.yaml): a placeable is
        # wrapped in U+2068/U+2069 when useIsolating is on and the
        # pattern carries more than one element — message references
        # included (rhoella/rhoella#444) — except bare text, units and
        # term references, which are never isolated.
        self.use_isolating = use_isolating

    def _apply_transform(self, text, spans=None):
        if self.transform is None:
            return text
        if spans is None:
            return self.transform(text)
        out = []
        pos = 0
        for start, length, literal in spans:
            if start > pos:
                out.append(text[pos:start])
            slice_ = text[start:start + length]
            out.append(slice_ if literal else self.transform(slice_))
            pos = start + length
        if pos < len(text):
            out.append(text[pos:])
        return "".join(out)

    # The elements isolation never wraps.
    NOT_ISOLATED_TAGS = ("text", "units", "term_ref")

    def format_pattern(self, elements, stack) -> str:
        out = []
        isolate = self.use_isolating and len(elements) > 1
        for element in elements:
            tag = element[0]
            if tag == "text":
                rendered = self._apply_transform(element[1],
                                                 element[2] if len(element) > 2 else None)
            elif tag == "units":
                rendered = _decode_units(element[1])
            elif tag == "var":
                rendered = self._format_var(element[1])
            elif tag == "message_ref":
                rendered = self._format_ref(element[1], stack)
            elif tag == "message_attr":
                rendered = self._format_attr_ref(element[1], element[2], stack)
            elif tag == "term_ref":
                rendered = self._format_term(element[1], element[2], stack)
            elif tag == "term_attr":
                rendered = self._format_term_attr(element[1], element[2],
                                                  element[3], stack)
            elif tag == "func_ref":
                rendered = self._format_function(element[1], element[2], stack)
            elif tag == "select":
                rendered = self._format_select(element, stack)
            else:
                rendered = ""
            if isolate and tag not in self.NOT_ISOLATED_TAGS:
                rendered = "⁨" + rendered + "⁩"
            out.append(rendered)
        return "".join(out)

    def _format_var(self, name) -> str:
        self.budget.spend()
        value = self.vars.get(name)
        if value is None:
            return "{$%s}" % name
        if value is True:
            return "true"
        if value is False:
            return "false"
        # A Fluent list variable (an array external argument) renders
        # as its elements joined with ", " (fluent.js semantics) — the
        # join convention the LIST builtin consumes.
        if isinstance(value, _LIST_TYPE):
            return ", ".join(str(item) for item in value)
        return str(value)

    def _format_ref(self, message_id, stack) -> str:
        self.budget.spend()
        entry = self.messages.get(message_id)
        if entry is None:
            return "{%s}" % message_id
        if message_id in stack:
            return "{%s}" % message_id
        if _entry_pattern(entry) is None:
            return "{%s}" % message_id
        return self.format_pattern(_entry_pattern(entry), stack + [message_id])

    def _format_attr_ref(self, message_id, attribute, stack) -> str:
        self.budget.spend()
        entry = self.messages.get(message_id)
        if entry is None:
            return "{%s.%s}" % (message_id, attribute)

        # Attribute chains cycle on their own keys: an attribute
        # referencing its own message's value resolves; only
        # attr -> attr chains cycle.
        cycle_key = "%s.%s" % (message_id, attribute)
        if cycle_key in stack:
            return "{%s}" % cycle_key

        elements = _entry_attrs(entry).get(attribute)
        if elements is None:
            return "{%s}" % cycle_key
        return self.format_pattern(elements, stack + [cycle_key])

    def _format_term(self, term_id, args, stack) -> str:
        self.budget.spend()
        entry = self.messages.get(term_id)
        if entry is None:
            return "{%s}" % term_id
        if term_id in stack:
            return "{%s}" % term_id
        if _entry_pattern(entry) is None:
            return "{%s}" % term_id

        # Term parameters bind WITHOUT the outer variables: upstream
        # semantics — externals are not inherited into term resolution,
        # only the call arguments are visible inside.
        named = args["named"] if args else {}
        bound = {name: self._render_arg(element, stack)
                 for name, element in named.items()}
        return _Formatter(self.messages, bound, self.budget,
                          self.functions, self.locale).format_pattern(
            _entry_pattern(entry), stack + [term_id])

    def _format_term_attr(self, term_id, attribute, args, stack) -> str:
        self.budget.spend()
        entry = self.messages.get(term_id)
        if entry is None:
            return "{%s.%s}" % (term_id, attribute)

        elements = _entry_attrs(entry).get(attribute)
        cycle_key = "%s.%s" % (term_id, attribute)
        if elements is None:
            return "{%s}" % cycle_key
        if cycle_key in stack:
            return "{%s}" % cycle_key

        # Term-attribute parameters bind without outer variables, like
        # term references (upstream: {-ship.gender(style: "chicago")}).
        named = args["named"] if args else {}
        bound = {name: self._render_arg(element, stack)
                 for name, element in named.items()}
        return _Formatter(self.messages, bound, self.budget,
                          self.functions, self.locale).format_pattern(
            elements, stack + [cycle_key])

    def _format_function(self, name, args, stack) -> str:
        """A function call resolves through the bundle's registry: an
        unregistered name renders the unknown-function fallback
        ``{FN()}`` (name only, per upstream); a registered callable
        receives the rendered positional arguments and named options,
        and a FunctionError renders the argument-error fallback
        ``FN()`` (no braces, per upstream's arity fixture)."""
        callable_ = self.functions.get(name)
        if callable_ is None:
            return "{%s()}" % name
        positional = [self._render_arg(element, stack)
                      for element in args["positional"]]
        named = {key: self._render_arg(element, stack)
                 for key, element in args["named"].items()}
        try:
            return callable_(*positional, **named)
        except FunctionError:
            return "%s()" % name

    def _format_select(self, element, stack) -> str:
        _, selector, variants, default = element
        value = self._render_arg(selector, stack)
        # Select matching mirrors the reference: exact string equality
        # first; then a numeric selector value falls back to the CLDR
        # plural category for the bundle locale ([one]/[other]-style
        # keys); the default arm is mandatory and matches last.
        arm = next((pattern for key, pattern in variants if key == value),
                   None)
        if arm is None:
            category = _selector_plural_category(value, self.locale)
            if category is not None:
                arm = next((pattern for key, pattern in variants
                            if key == category), None)
        return self.format_pattern(default if arm is None else arm, stack)

    def _render_arg(self, element, stack) -> str:
        tag = element[0]
        if tag == "var":
            return self._format_var(element[1])
        if tag == "text":
            return element[1]
        if tag == "message_ref":
            self.budget.spend()
            message_id = element[1]
            entry = self.messages.get(message_id)
            if entry is None:
                return "{%s}" % message_id
            # A cyclic reference — a message used as a select selector
            # (or call argument) that reaches the message being
            # formatted — falls back to its source form, as _format_ref
            # does; never recurse without bound (fuzz find, 2027-01-01:
            # `n = { n -> *[key] ... }`). Mirrors rhoella/rhoella#480
            # and the Rust core's render_arg guard (rhoella-rs#145).
            if message_id in stack:
                return "{%s}" % message_id
            pattern = _entry_pattern(entry)
            if pattern is None:
                return "{%s}" % message_id
            return self.format_pattern(pattern, stack + [message_id])
        return self.format_pattern([element], stack)


class Bundle:
    def __init__(self, functions: dict | None = None, locale: str = "en-US",
                 transform=None, use_isolating: bool = False):
        self.messages: dict[str, Message] = {}
        # The function registry: the ONLY source of function behavior —
        # an unregistered name keeps the ``{FN()}`` fallback. Starts as
        # a copy of Functions.DEFAULT; hosts add their own with
        # register().
        self.functions = functions if functions is not None else dict(Functions.DEFAULT)
        # The bundle locale: the CLDR plural category source for the
        # numeric SELECT arm.
        self.locale = locale
        # The bundle-level transform (fluent-rs's transform option): a
        # callable applied to the pattern's TEXT — never to string
        # literals, number literals, variables, function results or
        # variant keys.
        self.transform = transform
        # Whether placeables carry the U+2068/U+2069 isolation marks
        # (the reference's ``use_isolating``, default FALSE — normative
        # publication, no display marks in the artifact).
        self.use_isolating = use_isolating
        # The construction-error list (the reference's ``Bundle#errors``):
        # Parser records from the resources, Overriding records from
        # duplicate ids and registrations — the first definition wins.
        self.errors: list[BundleError] = []
        self._sources: list[str] = []
        self._native = None
        # The native lane carries neither host callables nor the
        # transform nor the isolation option: those bundles run the
        # pure engine.
        self._native_disabled = not (functions is None and locale == "en-US"
                                     and transform is None and not use_isolating)

    def register(self, name: str, callable_) -> "Bundle":
        """Register a function callable. Registered functions
        participate in call expressions ``{ FN($x, opt: "v") }``: the
        callable receives the rendered positional arguments and named
        options (strings), and returns the rendered string. A duplicate
        registration records an Overriding error and keeps the first
        definition (fluent-rs semantics)."""
        if name in self.functions:
            self.errors.append(
                BundleError("Overriding", f"function {name} is already registered"))
        else:
            self.functions[name] = callable_
        # Host callables cannot cross the FFI boundary: the pure engine runs.
        self._native_disabled = True
        self._native = None
        return self

    def add_resource(self, source: str) -> "Bundle":
        """A duplicate message id records an Overriding error and the
        FIRST definition wins (fluent-rs's allowOverrides=false
        default); parser junk and degenerate entries record Parser
        errors."""
        result = parse_with_junk(source)
        self.errors.extend(result.errors)
        for message in result.messages:
            if message.id in self.messages:
                self.errors.append(
                    BundleError("Overriding",
                                f"message {message.id} is already defined"))
            else:
                self.messages[message.id] = message
        self._sources.append(source)
        native = self._ensure_native()
        if native is not None:
            native.add_resource(source)
        return self

    def has_message(self, message_id: str) -> bool:
        """Whether a PUBLIC message is present (fluent-rs's hasMessage):
        terms never are, and an entry counts only when it carries a
        parsed value or at least one attribute with a parsed value —
        junk and the degenerate no-value shapes are not messages."""
        if message_id.startswith("-"):
            return False
        message = self.messages.get(message_id)
        if message is None:
            return False
        if message.pattern:
            return True
        return any(elements for elements in message.attributes.values())

    def _ensure_native(self):
        if self._native_disabled or not _native_active():
            return None
        if self._native is None:
            try:
                self._native = _NATIVE.NativeBundle()
                for source in self._sources[:-1]:
                    self._native.add_resource(source)
            except (AttributeError, TypeError):
                self._native_disabled = True
                self._native = None
        return self._native

    @staticmethod
    def _native_vars(variables: dict | None) -> dict | None:
        out = {}
        for key, value in (variables or {}).items():
            if isinstance(value, str):
                out[key] = value
            elif isinstance(value, (int, float, bool)):
                out[key] = str(value)
            else:
                return None
        return out

    def format(self, message_id: str, variables: dict | None = None,
               attribute: str | None = None) -> str | None:
        """Format a message. The null value ruling: a direct format of
        a message with no value (attributes-only, upstream NoValue)
        returns None — fluent.js and fluent-rs semantics. Unknown
        messages, unknown attributes and resolution errors still
        raise."""
        if not self._native_disabled:
            native = self._ensure_native()
            native_vars = self._native_vars(variables)
            if native is not None and native_vars is not None:
                try:
                    return native.format(message_id, _json.dumps(native_vars), attribute)
                except RuntimeError as error:
                    raise _native_error(str(error)) from None
        message = self.messages.get(message_id)
        if message is None:
            raise ResolutionError(f"unknown message {_inspect(message_id)}")
        if attribute is not None:
            pattern = message.attributes.get(attribute)
            if pattern is None:
                raise ResolutionError(
                    f"unknown attribute {_inspect(attribute)} on {_inspect(message_id)}")
        else:
            pattern = message.pattern
        if pattern is None:
            return None
        # Direct attribute formatting starts a fresh resolution stack.
        stack = [] if attribute is not None else [message_id]
        return _Formatter(self.messages, variables,
                          functions=self.functions,
                          locale=self.locale,
                          transform=self.transform,
                          use_isolating=self.use_isolating).format_pattern(
            pattern, stack)


def format(pattern: str, variables: dict | None = None,
           messages: dict | None = None,
           options: dict | None = None) -> str:
    """Format a raw pattern string directly: parses it as a Fluent
    pattern and resolves it against the variable bag. The entry point
    for hosts whose catalogs live outside FTL resources (e.g. label
    vocabularies carrying message values). ``options`` carries
    ``use_isolating`` (default False — normative publication, no
    display marks) and ``locale`` (default "en-US")."""
    options = options or {}
    table = {
        message_id: (_parse_elements(value, 0, None)[0], {})
        for message_id, value in (messages or {}).items()
    }
    return _Formatter(table, variables,
                      functions=dict(Functions.DEFAULT),
                      locale=options.get("locale", "en-US"),
                      use_isolating=options.get("use_isolating", False)).format_pattern(
        _parse_elements(pattern, 0, None)[0], [])


# ---------------------------------------------------------------------------
# The CLDR engine API (Kaleidl-style module functions): the audited
# surface every consumer of the twitter_cldr replacement calls. The
# data lives in the optional rhoella-cldr package (or any directory
# the host supplies); without it these raise CldrError naming the
# install — loud, never silently wrong.
# ---------------------------------------------------------------------------

def spellout(number, locale: str = "en-US",
             ruleset: str = "spellout-cardinal") -> str:
    """RBNF-backed number spelling: rhoella.spellout(42, locale="ja") →
    "四十二". `ruleset` selects a baked ruleset ("spellout-cardinal" is
    the locale's citation cardinal; "spellout-ordinal" and friends are
    addressable). A decimal number (float or decimal string — the
    fraction subset, rhoella#170) spells the fraction rules. Raises
    rhoella.CldrError for locales or rulesets the package lacks and
    for rule syntax beyond the evaluator's documented subset — never
    silently wrong."""
    if isinstance(number, bool) or not isinstance(number, (int, float, str)):
        raise UnsupportedRuleError(f"not a number: {_inspect(number)}")
    if _native_active():
        if isinstance(number, int):
            return _native_call(_NATIVE.spellout, number, locale, ruleset)
        bound = getattr(_NATIVE, "spellout_decimal", None)
        if bound is not None:
            return _native_call(bound, str(number), locale, ruleset)
    return Cldr.spellout(number, locale=locale, ruleset=ruleset)


def ordinal(number, locale: str = "en-US",
            ruleset: str = "spellout-ordinal") -> str:
    """The ordinal surface: rhoella.ordinal(1) → "first"; ja/zh
    ordinate forms come from their baked roles. `ruleset` selects a
    baked ruleset (default "spellout-ordinal", the citation ordinal)."""
    if isinstance(number, bool) or not isinstance(number, (int, float, str)):
        raise UnsupportedRuleError(f"not a number: {_inspect(number)}")
    if _native_active():
        if isinstance(number, int):
            return _native_call(_NATIVE.ordinal, number, locale, ruleset)
        bound = getattr(_NATIVE, "ordinal_decimal", None)
        if bound is not None:
            return _native_call(bound, str(number), locale, ruleset)
    return Cldr.ordinal(number, locale=locale, ruleset=ruleset)


def currency_name(code: str, locale: str = "en-US") -> str | None:
    """The currency vocabulary (cldr-numbers-full): the display name
    ("dollar des États-Unis"). None through the subtag ladder for a
    locale the package lacks; CldrError for a currency the package does
    not carry — the units family's contract (the {0} stays the host's)."""
    if _native_active():
        return _native_call(_NATIVE.currency_name, code, locale)
    return Cldr.currency_name(code, locale)


def currency_symbol(code: str, locale: str = "en-US",
                    form: str = "standard") -> str | None:
    """The currency's symbol ("$US"); `form` selects the narrow symbol.
    CLDR's fallback laws apply: narrow falls back to standard, and a
    currency without a symbol resolves to its ISO code (as ICU does)."""
    if _native_active():
        return _native_call(_NATIVE.currency_symbol, code, locale, form)
    return Cldr.currency_symbol(code, locale, form)


def currency_pattern(code: str, count, locale: str = "en-US") -> str | None:
    """The currency's amount pattern for a count ("{0} dollar des
    États-Unis") — the count derives the plural category through the
    package's rules; the {0} stays the host's to fill."""
    if _native_active():
        return _native_call(_NATIVE.currency_pattern, code, str(count), locale)
    return Cldr.currency_pattern(code, count, locale)


def date_pattern(locale: str = "en-US", kind: str = "date",
                 format: str = "long") -> str | None:
    """The date/time format patterns (cldr-dates-full's gregorian): the
    twelve standard patterns (date/time/datetime x full/long/medium/
    short). Rhoella owns the PATTERNS — a datetime pattern composes
    through {1}/{0}, which stay the host's to fill. None through the
    subtag ladder for a locale the package lacks; CldrError for an
    unknown kind or width."""
    if _native_active():
        return _native_call(_NATIVE.date_pattern, locale, kind, format)
    return Cldr.date_pattern(locale, kind, format)


def date_skeleton(locale: str = "en-US", skeleton: str = "") -> str | None:
    """The pattern for a CLDR skeleton ("yMd" → "M/d/y") — ICU's
    skeleton API surface. None for a skeleton or locale the package
    lacks (a lookup miss, not an error)."""
    if _native_active():
        return _native_call(_NATIVE.date_skeleton, locale, skeleton)
    return Cldr.date_skeleton(locale, skeleton)


def date_field_name(field: str, locale: str = "en-US") -> str | None:
    """The relative-date vocabulary (cldr-dates-full's fields): the
    field's display name ("day" / "jour"). None through the subtag
    ladder for a locale the package lacks."""
    if _native_active():
        return _native_call(_NATIVE.date_field_name, field, locale)
    return Cldr.date_field_name(field, locale)


def relative_date(field: str, offset: int, locale: str = "en-US") -> str | None:
    """The exact relative for an offset ("yesterday" for day/-1). None
    for an offset the locale lacks an exact form for (a lookup miss)."""
    if _native_active():
        return _native_call(_NATIVE.relative_date, field, offset, locale)
    return Cldr.relative_date(field, offset, locale)


def relative_time_pattern(field: str, count, locale: str = "en-US",
                          direction: str = "future") -> str | None:
    """The relative-time pattern for a count ("{0} days ago") — the
    count derives the plural category through the package's rules; the
    {0} stays the host's to fill."""
    if _native_active():
        return _native_call(_NATIVE.relative_time_pattern, field, str(count),
                            locale, direction)
    return Cldr.relative_time_pattern(field, count, locale, direction)


def time_zone_name(zone: str, locale: str = "en-US", width: str = "long",
                   kind: str = "generic") -> str | None:
    """The localized name for a time zone (rhoella/rhoella#184): the
    zone's own table name when the locale carries one (CLDR 49:
    Etc/UTC), else the name of the zone's current metazone. None for a
    zone or locale the package lacks; an unknown width or kind raises
    CldrError."""
    if _native_active():
        return _native_call(_NATIVE.time_zone_name, zone, locale, width, kind)
    return Cldr.time_zone_name(zone, locale, width, kind)


def time_zone_exemplar_city(zone: str, locale: str = "en-US") -> str | None:
    """The locale's exemplar city for a time zone (rhoella/rhoella#184)."""
    if _native_active():
        return _native_call(_NATIVE.time_zone_exemplar_city, zone, locale)
    return Cldr.time_zone_exemplar_city(zone, locale)


def metazone_name(metazone: str, locale: str = "en-US", width: str = "long",
                  kind: str = "generic") -> str | None:
    """The localized name of a CLDR metazone (rhoella/rhoella#184)."""
    if _native_active():
        return _native_call(_NATIVE.metazone_name, metazone, locale, width, kind)
    return Cldr.metazone_name(metazone, locale, width, kind)


def time_zone_formats(locale: str = "en-US") -> dict | None:
    """The locale's time zone format templates (rhoella/rhoella#184)."""
    if _native_active():
        value = _native_call(_NATIVE.time_zone_formats, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.time_zone_formats(locale)


def time_zone_metazone(zone: str) -> str | None:
    """The current metazone of a time zone (rhoella/rhoella#184): the
    derived zone → metazone map. None for a zone the package does not
    map."""
    if _native_active():
        return _native_call(_NATIVE.time_zone_metazone, zone)
    return Cldr.time_zone_metazone(zone)


def date_interval_patterns(locale: str, skeleton: str) -> dict | None:
    """The date interval formats (rhoella/rhoella#166): the skeleton
    greatest-difference map ({"d": "MMM d – d, y", ...}). None for a
    locale the package lacks (subtag ladder) or an unknown skeleton (a
    lookup miss, not an error). The {0}/{1} placeholders stay the
    host's to fill."""
    if _native_active():
        return _native_call(_NATIVE.date_interval_patterns, locale, skeleton)
    return Cldr.date_interval_patterns(locale, skeleton)


def date_interval_pattern(locale: str, skeleton: str,
                          greatest_difference: str) -> str | None:
    """The interval pattern for two datetimes whose greatest difference
    is greatest_difference ("y"/"M"/"d"/"H"/"m"/"a"/...): the
    skeleton's pattern for that component, or the locale's
    intervalFormatFallback when the skeleton lacks the component. None
    for a locale or skeleton the package lacks, and when no fallback is
    prescribed."""
    if _native_active():
        return _native_call(_NATIVE.date_interval_pattern, locale, skeleton,
                            greatest_difference)
    return Cldr.date_interval_pattern(locale, skeleton, greatest_difference)


def interval_format_fallback(locale: str) -> str | None:
    """The locale's intervalFormatFallback template ("{0} – {1}").
    None for a locale the package lacks."""
    if _native_active():
        return _native_call(_NATIVE.interval_format_fallback, locale)
    return Cldr.interval_format_fallback(locale)


def delimiters(locale: str) -> dict | None:
    """The per-locale CLDR delimiters (rhoella-cldr >= 0.2.7, rhoella#93):
    quotation_start/end and alternate_quotation_start/end — the
    punctuation profiles' quotes basis. None for locales the package
    lacks — the fallback law."""
    if _native_active():
        value = _native_call(_NATIVE.delimiters, locale)
        return _json.loads(value) if value is not None else None
    return _cldr_delimiters(locale)


def rbnf_rulesets(locale: str = "en-US") -> dict:
    """The RBNF discovery surface: the public rulesets a locale's baked
    groups carry (the names spellout/ordinal accept) and the roles map
    (the citation cardinal/ordinal, None where CLDR has none). Raises
    rhoella.CldrError for a locale the package lacks."""
    if _native_active():
        return _json.loads(_native_call(_NATIVE.rbnf_rulesets, locale))
    return Cldr.rbnf_rulesets(locale)


def calendar_symbols(locale: str, calendar: str = "gregorian") -> dict | None:
    """The symbol tables for a calendar in a locale (rhoella/rhoella#169):
    months, days, dayPeriods, quarters, eras — gregorian by default, plus
    the sixteen non-gregorian CLDR calendars. None for a locale the
    package lacks; an unknown calendar name raises CldrError."""
    if _native_active():
        value = _native_call(_NATIVE.calendar_symbols, locale, calendar)
        return _json.loads(value) if value is not None else None
    return Cldr.calendar_symbols(locale, calendar)


def display_name(code: str, locale: str = "en-US",
                 kind: str = "language") -> str | None:
    """The display name for a code (language, script or territory) in a
    locale (rhoella#39): display_name("de", "fr") → "allemand". None for
    a code or locale the package lacks — the locale-function fallback
    law; an unknown kind raises CldrError."""
    if _native_active():
        return _native_call(_NATIVE.display_name, code, locale, kind)
    return Cldr.display_name(code, locale, kind=kind)

def code_pattern(kind: str, locale: str = "en-US") -> str | None:
    """The code pattern for a display-name kind (rhoella/rhoella#171):
    "Language: {0}" / "Script: {0}" / "Region: {0}" — the {0} stays the
    host's to fill."""
    if _native_active():
        return _native_call(_NATIVE.code_pattern, kind, locale)
    return Cldr.code_pattern(kind, locale)


def locale_display_pattern(locale: str = "en-US") -> dict | None:
    """The locale display pattern (rhoella/rhoella#437): the three CLDR
    patterns that compose localized display names — locale_pattern
    ("{0} ({1})"), locale_separator ("{0}, {1}") and
    locale_key_type_pattern ("{0}: {1}"). None for a locale the package
    lacks."""
    if _native_active():
        value = _native_call(_NATIVE.locale_display_pattern, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.locale_display_pattern(locale)


def subdivision_names(locale: str = "en-US") -> dict | None:
    """The subdivision display names (rhoella/rhoella#435): the locale's
    CLDR cldr-subdivisions-full record — names (code → display name),
    locale and inherited_from. English carries the full table; the other
    locales the localized entries they define. None for a locale the
    package carries none for."""
    if _native_active():
        value = _native_call(_NATIVE.subdivision_names, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.subdivision_names(locale)


def subdivision_name(code: str, locale: str = "en-US") -> str | None:
    """One subdivision display name (rhoella/rhoella#435): None for an
    unknown code or locale."""
    if _native_active():
        return _native_call(_NATIVE.subdivision_name, code, locale)
    return Cldr.subdivision_name(code, locale)


def unit_name(unit: str, locale: str = "en-US", form: str = "long") -> str | None:
    """The unit vocabulary (the units-domain model): the unit's display
    name ("kilometers") in a locale and form; None for a locale the
    package lacks — the locale-function fallback law; CldrError for a
    unit the package does not carry."""
    if _native_active():
        return _native_call(_NATIVE.unit_name, unit, locale, form)
    return Cldr.unit_name(unit, locale, form)


def unit_pattern(unit: str, count, locale: str = "en-US",
                 form: str = "long") -> str | None:
    """The unit's pattern for a count ("{0} kilometers"): the count is
    the NUMBER (the plural category derives through the package's
    rules) or a category name; None for a locale the package lacks."""
    if _native_active():
        return _native_call(_NATIVE.unit_pattern, unit, str(count), locale, form)
    return Cldr.unit_pattern(unit, count, locale, form=form)


def unit_compound_pattern(compound: str, count=None, locale: str = "en-US",
                          form: str = "long") -> str | None:
    """A compound pattern: per, times, power2, power3 — the powers
    carry per-category forms (pass a count); None for a locale the
    package lacks."""
    if _native_active():
        count_text = None if count is None else str(count)
        return _native_call(_NATIVE.unit_compound_pattern, compound, count_text, locale, form)
    return Cldr.unit_compound_pattern(compound, count=count, locale=locale, form=form)


def unit_sequence(items, locale: str = "en-US", form: str = "long") -> str:
    """The mixed-unit composition (rhoella/rhoella#168, TR35 Unit
    Sequences): join already-localized unit quantities with the locale's
    unit listPattern at the width the form names (long → unit, short →
    unit-short, narrow → unit-narrow); the list law's ", " join is the
    locale-miss fallback."""
    if _native_active():
        return _native_call(_NATIVE.unit_sequence,
                            _json.dumps([str(item) for item in items]), locale, form)
    return Cldr.unit_sequence(items, locale=locale, form=form)


def duration_pattern(kind: str, locale: str = "en-US") -> str | None:
    """The durationUnit pattern (rhoella/rhoella#168): "h:mm" / "h:mm:ss"
    / "m:ss" for the skeleton type; None for a locale the package lacks."""
    if _native_active():
        return _native_call(_NATIVE.duration_pattern, kind, locale)
    return Cldr.duration_pattern(kind, locale)


def coordinate_unit_name(locale: str = "en-US", form: str = "long") -> str | None:
    """The coordinateUnit display name ("cardinal direction" /
    "direction") per form (rhoella/rhoella#168); None for a locale the
    package lacks."""
    if _native_active():
        return _native_call(_NATIVE.coordinate_unit_name, locale, form)
    return Cldr.coordinate_unit_name(locale, form=form)


def coordinate_unit_pattern(direction: str, locale: str = "en-US",
                            form: str = "long") -> str | None:
    """The coordinateUnit direction template ("{0} east") per form
    (rhoella/rhoella#168); None for a locale the package lacks."""
    if _native_active():
        return _native_call(_NATIVE.coordinate_unit_pattern, direction, locale, form)
    return Cldr.coordinate_unit_pattern(direction, locale, form=form)


def number_symbols(locale: str) -> dict | None:
    """The number-symbol record for a locale (rhoella#25): decimal/
    group/plus/minus/percent signs, minimumGroupingDigits and the
    decimal pattern — the per-locale symbol set number formatting
    needs (the plurimath surface). None for locales the package lacks;
    CldrError when no package is installed."""
    if _native_active():
        value = _native_call(_NATIVE.number_symbols, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.number_symbols(locale)


def number_format(locale: str) -> dict | None:
    """The number config for a locale (rhoella#35): the symbol record plus
    "patterns" (the decimal pattern) and "grouping" (primary / secondary
    sizes read off it) with minimumGroupingDigits as an int — the l10n
    config the number renderer (plurimath) consumes. None for locales the
    package lacks; CldrError when no package is installed."""
    if _native_active():
        value = _native_call(_NATIVE.number_format, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.number_format(locale)


def number_patterns(locale: str = "en-US") -> dict | None:
    """The remaining number config for a locale (rhoella/rhoella#436): the
    scientific format pattern, the rational (fraction) patterns and the
    misc patterns (approximately / atLeast / atMost / range) — beside the
    decimal/percent/currency patterns of number_format. None for a
    locale the package lacks."""
    if _native_active():
        value = _native_call(_NATIVE.number_patterns, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.number_patterns(locale)


def plural_category(number, locale: str = "en-US",
                    type: str = "cardinal") -> str:
    """The CLDR plural category for a number in a locale (delegates to
    the package-fed evaluator behind the plural selectors). `type`
    selects the CLDR table: "cardinal" (default) or "ordinal"."""
    if _native_active():
        return _native_call(_NATIVE.plural_category, str(number), locale, type)
    return PluralRules.category(number, locale, type)


def plural_range(start, end, locale: str = "en-US") -> str:
    """The CLDR plural category for a range (rhoella/rhoella#187): the
    TR35 plural-ranges table maps a <start, end> plural-category pair to
    the category of the range; each of start/end is a number (the
    category derives through the plural rules) or a category name; a
    missing pair — or a locale the table lacks — falls to the TR35
    default: the end category."""
    if _native_active():
        return _native_call(_NATIVE.plural_range, str(start), str(end), locale)
    return Cldr.plural_range(start, end, locale)


def week_data(locale: str = "en-US") -> dict | None:
    """The week vocabulary for a locale (rhoella/rhoella#190): the
    resolved weekData record — region, first_day, min_days,
    weekend_start, weekend_end and week_of_preference. None for a locale
    the package lacks."""
    if _native_active():
        value = _native_call(_NATIVE.week_data, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.week_data(locale)


def measurement_data(locale: str = "en-US") -> dict | None:
    """The measurement vocabulary for a locale (rhoella/rhoella#212): the
    territory-resolved measurementData record — region, measurement_system,
    temperature_system, paper_size. None for a locale the package lacks."""
    if _native_active():
        value = _native_call(_NATIVE.measurement_data, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.measurement_data(locale)


def locale_layout(locale: str = "en-US") -> dict | None:
    """The locale layout facts (rhoella/rhoella#259): character_order
    (left-to-right / right-to-left) and line_order (top-to-bottom),
    through the locale ladder. None for a locale the package lacks."""
    if _native_active():
        value = _native_call(_NATIVE.locale_layout, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.locale_layout(locale)


def context_transforms(locale: str = "en-US") -> dict | None:
    """The context transforms for a locale (rhoella/rhoella#256): the
    usage -> context -> transform map. The locales whose ladder declares
    none take {}; None for a locale the package lacks."""
    if _native_active():
        value = _native_call(_NATIVE.context_transforms, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.context_transforms(locale)


def context_transform(locale: str, usage: str, context: str) -> str | None:
    """One context transform (rhoella/rhoella#256). None when unlisted."""
    if _native_active():
        return _native_call(_NATIVE.context_transform, locale, usage, context)
    return Cldr.context_transform(locale, usage, context)


def character_labels(locale: str = "en-US") -> dict | None:
    """The character labels for a locale (rhoella/rhoella#257): the
    {"labels", "patterns"} record. None for a locale the package lacks."""
    if _native_active():
        value = _native_call(_NATIVE.character_labels, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.character_labels(locale)


def character_label(locale: str, key: str) -> str | None:
    """One character label (rhoella/rhoella#257); None unknown key."""
    if _native_active():
        return _native_call(_NATIVE.character_label, locale, key)
    return Cldr.character_label(locale, key)


def character_label_pattern(locale: str, key: str) -> str | None:
    """One character-label pattern (rhoella/rhoella#257); None unknown."""
    if _native_active():
        return _native_call(_NATIVE.character_label_pattern, locale, key)
    return Cldr.character_label_pattern(locale, key)


def typographic_names(locale: str = "en-US") -> dict | None:
    """The typographic names for a locale (rhoella/rhoella#258): the
    axis_names / style_names / feature_names record. None unknown."""
    if _native_active():
        value = _native_call(_NATIVE.typographic_names, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.typographic_names(locale)


def typographic_name(locale: str, code: str) -> str | None:
    """One typographic name (rhoella/rhoella#258); None unknown code."""
    if _native_active():
        return _native_call(_NATIVE.typographic_name, locale, code)
    return Cldr.typographic_name(locale, code)


def exemplar_characters(locale: str = "en-US") -> dict | None:
    """The exemplar character sets for a locale (rhoella/rhoella#255):
    the characters record. None for a locale the package lacks."""
    if _native_active():
        value = _native_call(_NATIVE.exemplar_characters, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.exemplar_characters(locale)


def compact_decimal_formats(locale: str = "en-US") -> dict | None:
    """The compact decimal patterns for a locale (rhoella/rhoella#254):
    the short/long magnitude maps. None for a locale the package lacks."""
    if _native_active():
        value = _native_call(_NATIVE.compact_decimal_formats, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.compact_decimal_formats(locale)


def compact_decimal_pattern(locale: str, magnitude, count: str = "other",
                            style: str = "short") -> str | None:
    """One compact decimal pattern (rhoella/rhoella#254); None unknown."""
    if _native_active():
        return _native_call(_NATIVE.compact_decimal_pattern, locale, str(magnitude),
                            count, style)
    return Cldr.compact_decimal_pattern(locale, magnitude, count, style)


def currency_spacing(locale: str = "en-US") -> dict | None:
    """The currency spacing rules for a locale (rhoella/rhoella#260): the
    before_currency / after_currency records. None unknown."""
    if _native_active():
        value = _native_call(_NATIVE.currency_spacing, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.currency_spacing(locale)


def number_symbols_for(locale: str, numbering_system: str = "latn") -> dict | None:
    """The per-numbering-system symbol record for a locale
    (rhoella/rhoella#262). None for an unknown system or locale."""
    if _native_active():
        value = _native_call(_NATIVE.number_symbols_for, locale, numbering_system)
        return _json.loads(value) if value is not None else None
    return Cldr.number_symbols_for(locale, numbering_system)


def rg_scope() -> list:
    """The CLDR regional-grouping scope table (rhoella/rhoella#261): the
    ordered rgPath declarations."""
    if _native_active():
        value = _native_call(_NATIVE.rg_scope)
        return _json.loads(value) if value is not None else []
    return Cldr.rg_scope()


def canonical_locale(locale: str = "en-US") -> str:
    """The canonicalized locale id (rhoella/rhoella#215): TR35 Annex C —
    the alias-rule canonicalization (iw -> he, sh -> sr-Latn, en-UK ->
    en-GB, ...)."""
    if _native_active():
        return _native_call(_NATIVE.canonical_locale, locale)
    return Cldr.canonical_locale(locale)


def numbering_system(code: str) -> dict | None:
    """The numbering-system registry record for a code (rhoella/rhoella#218):
    {"type": "numeric", "digits": ...} or {"type": "algorithmic", "rules": ...}.
    None for an unknown code."""
    if _native_active():
        value = _native_call(_NATIVE.numbering_system, code)
        return _json.loads(value) if value is not None else None
    return Cldr.numbering_system(code)


def numbering_systems() -> dict:
    """The whole numbering-system registry (rhoella/rhoella#218): the 97
    CLDR systems keyed by code (78 numeric, 19 algorithmic)."""
    if _native_active():
        return _json.loads(_native_call(_NATIVE.numbering_systems))
    return Cldr.numbering_systems()


def default_numbering_system(locale: str = "en-US") -> str | None:
    """The locale's default numbering system (rhoella/rhoella#218): the
    defaultNumberingSystem id through the locale ladder. None for a locale
    the package lacks."""
    if _native_active():
        return _native_call(_NATIVE.default_numbering_system, locale)
    return Cldr.default_numbering_system(locale)


def other_numbering_systems(locale: str = "en-US") -> dict | None:
    """The locale's alternative numbering systems (rhoella/rhoella#218):
    the native/traditional/finance map through the locale ladder. None for
    a locale the package lacks."""
    if _native_active():
        value = _native_call(_NATIVE.other_numbering_systems, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.other_numbering_systems(locale)


def territory_containment(code: str) -> dict | None:
    """The territory containment record for a code (rhoella/rhoella#221):
    the container record — contains, the grouping / deprecated status
    child lists and is_grouping on the six grouping containers. None for
    a code that is not a container."""
    if _native_active():
        value = _native_call(_NATIVE.territory_containment, code)
        return _json.loads(value) if value is not None else None
    return Cldr.territory_containment(code)


def territory_contains(code: str) -> list | None:
    """The codes a territory container contains (rhoella/rhoella#221):
    the record's contains list. None for a code that is not a container."""
    if _native_active():
        value = _native_call(_NATIVE.territory_contains, code)
        return _json.loads(value) if value is not None else None
    return Cldr.territory_contains(code)


def territory_containers(code: str) -> list:
    """The containers a territory code is contained in (rhoella/rhoella#221):
    the inverse of the containment map, sorted; empty for a code no
    container carries."""
    if _native_active():
        return _json.loads(_native_call(_NATIVE.territory_containers, code))
    return Cldr.territory_containers(code)


def windows_zone(windows_id: str, territory: str = "001") -> list | None:
    """The Windows time zone mapping for a Windows zone id
    (rhoella/rhoella#224): the IANA time zone ids for the territory — the
    territory's entry when present, else the 001 default. None for an
    unknown Windows zone name."""
    if _native_active():
        value = _native_call(_NATIVE.windows_zone, windows_id, territory)
        return _json.loads(value) if value is not None else None
    return Cldr.windows_zone(windows_id, territory)


def windows_zones() -> dict:
    """The whole Windows time zone mapping registry (rhoella/rhoella#224):
    Windows zone name -> {territory -> [IANA ids]} over the 142 zones."""
    if _native_active():
        return _json.loads(_native_call(_NATIVE.windows_zones))
    return Cldr.windows_zones()


def windows_zone_name(iana_id: str) -> str | None:
    """The Windows zone name of an IANA time zone id (rhoella/rhoella#224):
    the reverse of the mapping. None for an unknown IANA id."""
    if _native_active():
        return _native_call(_NATIVE.windows_zone_name, iana_id)
    return Cldr.windows_zone_name(iana_id)


def subdivision_contains(code: str) -> list | None:
    """The subdivision containment record for a code (rhoella/rhoella#227):
    the container code's contained subdivision codes. None for an unknown
    code."""
    if _native_active():
        value = _native_call(_NATIVE.subdivision_contains, code)
        return _json.loads(value) if value is not None else None
    return Cldr.subdivision_contains(code)


def subdivision_container(code: str) -> str | None:
    """The container of a subdivision code (rhoella/rhoella#227): the
    unique reverse lookup. None for an unknown subdivision code."""
    if _native_active():
        return _native_call(_NATIVE.subdivision_container, code)
    return Cldr.subdivision_container(code)


def subdivision_containment() -> dict:
    """The whole subdivision containment registry (rhoella/rhoella#227):
    container code -> [subdivision codes] over the 413 containers."""
    if _native_active():
        return _json.loads(_native_call(_NATIVE.subdivision_containment))
    return Cldr.subdivision_containment()


def character_fallback(code: str) -> list | None:
    """The character fallback record for a code point (rhoella/rhoella#230):
    the ordered substitute strings for a U+XXXX code point. None for an
    unknown code point."""
    if _native_active():
        value = _native_call(_NATIVE.character_fallback, code)
        return _json.loads(value) if value is not None else None
    return Cldr.character_fallback(code)


def character_fallbacks() -> dict:
    """The whole character fallback registry (rhoella/rhoella#230): the
    169 code points -> ordered substitute strings."""
    if _native_active():
        return _json.loads(_native_call(_NATIVE.character_fallbacks))
    return Cldr.character_fallbacks()


def language_matching() -> dict:
    """The language-matching data record (rhoella/rhoella#233): the whole
    baked language-matching resource — paradigm_locales, match_variables,
    match_variable_regions and the 381 language_match rules in table
    order."""
    if _native_active():
        return _json.loads(_native_call(_NATIVE.language_matching))
    return Cldr.language_matching()


def language_match_distance(desired: str, supported: str) -> int:
    """The language-matching distance (rhoella/rhoella#233): TR35's
    matching distance (MD) between a desired and a supported locale over
    the written language-matching table."""
    if _native_active():
        return _native_call(_NATIVE.language_match_distance, desired, supported)
    return Cldr.language_match_distance(desired, supported)


def grammatical_data() -> dict:
    """The grammatical-features data record (rhoella/rhoella#236): the whole
    baked grammatical-features resource — the 61 nominal-target locale
    records, the three derivation records (und, de, fr) and the 55-locale
    person-list gender policy."""
    if _native_active():
        return _json.loads(_native_call(_NATIVE.grammatical_data))
    return Cldr.grammatical_data()


def grammatical_features(locale: str = "en-US") -> dict | None:
    """The nominal grammatical-feature record for a locale
    (rhoella/rhoella#236): the grammatical features the language's
    nominals inflect, through the locale ladder. None for a locale the
    package lacks."""
    if _native_active():
        value = _native_call(_NATIVE.grammatical_features, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.grammatical_features(locale)


def grammatical_derivations(locale: str = "en-US") -> dict:
    """The grammatical derivation rules for a locale (rhoella/rhoella#236):
    derive_compound / derive_component — the locale's own record where
    CLDR carries one (de, fr), else the root und record."""
    if _native_active():
        return _json.loads(_native_call(_NATIVE.grammatical_derivations, locale))
    return Cldr.grammatical_derivations(locale)


def person_list_gender(locale: str = "en-US") -> str | None:
    """The person-list gender policy for a locale (rhoella/rhoella#236):
    neutral / mixedNeutral / maleTaints, through the locale ladder."""
    if _native_active():
        return _native_call(_NATIVE.person_list_gender, locale)
    return Cldr.person_list_gender(locale)


def emoji_annotation(emoji: str, locale: str = "en-US") -> dict | None:
    """The emoji annotation record for one emoji (rhoella/rhoella#239):
    {"default": [keywords...], "tts": [name]} — the locale's own
    annotation map first, then its parent subtag maps (en-AU -> en);
    None when no candidate carries the key."""
    if _native_active():
        value = _native_call(_NATIVE.emoji_annotation, emoji, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.emoji_annotation(emoji, locale)


def emoji_annotations(locale: str = "en-US") -> dict | None:
    """The emoji annotation map for a locale (rhoella/rhoella#239):
    through the subtag ladder; None for a locale the package lacks."""
    if _native_active():
        value = _native_call(_NATIVE.emoji_annotations, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.emoji_annotations(locale)


def bcp47_keywords() -> dict:
    """The whole BCP 47 extension keyword registry (rhoella/rhoella#242)."""
    if _native_active():
        return _json.loads(_native_call(_NATIVE.bcp47_keywords))
    return Cldr.bcp47_keywords()


def bcp47_keyword(key: str) -> dict | None:
    """The BCP 47 keyword record for a key (rhoella/rhoella#242)."""
    if _native_active():
        value = _native_call(_NATIVE.bcp47_keyword, key)
        return _json.loads(value) if value is not None else None
    return Cldr.bcp47_keyword(key)


def subdivision_alias(code: str) -> dict | None:
    """The subdivision alias record for a code (rhoella/rhoella#242)."""
    if _native_active():
        value = _native_call(_NATIVE.subdivision_alias, code)
        return _json.loads(value) if value is not None else None
    return Cldr.subdivision_alias(code)


def zone_alias(zone_id: str) -> dict | None:
    """The time zone alias record for a zone id (rhoella/rhoella#242)."""
    if _native_active():
        value = _native_call(_NATIVE.zone_alias, zone_id)
        return _json.loads(value) if value is not None else None
    return Cldr.zone_alias(zone_id)


def person_names(locale: str = "en-US") -> dict | None:
    """The person-names record for a locale (rhoella/rhoella#245)."""
    if _native_active():
        value = _native_call(_NATIVE.person_names, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.person_names(locale)


def person_name_order(locale: str = "en-US") -> str | None:
    """The locale's default name order (rhoella/rhoella#245)."""
    if _native_active():
        return _native_call(_NATIVE.person_name_order, locale)
    return Cldr.person_name_order(locale)


def person_name_pattern(locale: str = "en-US", order: str | None = None,
                        length: str | None = None, usage: str | None = None,
                        formality: str | None = None) -> str | None:
    """One person-name pattern from the personName graph (rhoella/rhoella#245)."""
    if _native_active():
        return _native_call(_NATIVE.person_name_pattern, locale, order, length, usage, formality)
    return Cldr.person_name_pattern(locale, order=order, length=length,
                                    usage=usage, formality=formality)


def locale_keywords(locale: str = "en-US") -> dict | None:
    """The Unicode locale extension (-u-) keywords of a locale id (rhoella/rhoella#248)."""
    if _native_active():
        value = _native_call(_NATIVE.locale_keywords, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.locale_keywords(locale)


def segmentations(locale: str = "en-US") -> dict | None:
    """The segmentation metadata for a locale (rhoella/rhoella#249)."""
    if _native_active():
        value = _native_call(_NATIVE.segmentations, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.segmentations(locale)


def sentence_suppressions(locale: str = "en-US") -> list | None:
    """The SentenceBreak suppression list for a locale (rhoella/rhoella#249)."""
    if _native_active():
        value = _native_call(_NATIVE.sentence_suppressions, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.sentence_suppressions(locale)


def grapheme_boundaries(text: str, locale: str | None = None) -> list:
    """The UAX #29 extended grapheme-cluster boundaries of text
    (rhoella/rhoella#442): Unicode code point offsets — always starting
    with 0 and ending with len(text); [0] for the empty text. ``locale``
    selects a baked CLDR locale override through the subtag ladder; None
    evaluates the root rule chain."""
    return _segmentation.boundaries("grapheme", text, locale=locale)


def word_boundaries(text: str, locale: str | None = None) -> list:
    """The UAX #29 default word boundaries of text (rhoella/rhoella#442):
    Unicode code point offsets — always starting with 0 and ending with
    len(text); [0] for the empty text; every segment including whitespace
    and punctuation (no word-likeness classification)."""
    return _segmentation.boundaries("word", text, locale=locale)


def sentence_boundaries(text: str, locale: str | None = None) -> list:
    """The UAX #29 default sentence boundaries of text
    (rhoella/rhoella#442): Unicode code point offsets — always starting
    with 0 and ending with len(text); [0] for the empty text. The CLDR
    abbreviation suppressions (sentence_suppressions) are a separate
    vocabulary the caller applies."""
    return _segmentation.boundaries("sentence", text, locale=locale)


def line_break_opportunities(text: str, locale: str | None = None) -> list:
    """The UAX #14 line-break opportunities of text (rhoella/rhoella#442):
    Unicode code point offsets — no 0 (LB2 never breaks at the start),
    every break position in (0, len(text)] including mandatory breaks,
    ending with len(text); [] for the empty text."""
    return _segmentation.boundaries("line", text, locale=locale)


def segment(text: str, kind, locale: str | None = None) -> list:
    """The segments of text cut at its boundaries (rhoella/rhoella#442):
    the substrings between consecutive boundary offsets. ``kind`` is
    'grapheme', 'word', 'sentence' or 'line' (the aliases 'graphemes',
    'words', 'sentences', 'lines', 'grapheme_cluster(s)' are accepted);
    an unknown kind raises ValueError."""
    return _segmentation.segments(kind, text, locale=locale)


def unit_gender(unit: str, locale: str = "en-US", form: str = "long") -> str | None:
    """The unit's grammatical gender (rhoella/rhoella#250)."""
    if _native_active():
        return _native_call(_NATIVE.unit_gender, unit, locale, form)
    return Cldr.unit_gender(unit, locale, form)


def unit_grammatical_pattern(unit: str, count, locale: str = "en-US",
                             form: str = "long",
                             grammatical_case: str = "") -> str | None:
    """The case-qualified unit pattern (rhoella/rhoella#250)."""
    if _native_active():
        return _native_call(_NATIVE.unit_grammatical_pattern, unit, str(count),
                            locale, form, grammatical_case)
    return Cldr.unit_grammatical_pattern(unit, count, locale, form, grammatical_case)


def emoji_derived_annotation(emoji: str, locale: str = "en-US") -> dict | None:
    """The derived emoji annotation record for one emoji (rhoella/rhoella#251)."""
    if _native_active():
        value = _native_call(_NATIVE.emoji_derived_annotation, emoji, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.emoji_derived_annotation(emoji, locale)


def emoji_derived_annotations(locale: str = "en-US") -> dict | None:
    """The derived emoji annotation map for a locale (rhoella/rhoella#251)."""
    if _native_active():
        value = _native_call(_NATIVE.emoji_derived_annotations, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.emoji_derived_annotations(locale)


def currency_fraction(code: str) -> dict:
    """The currency fraction metadata for a code (rhoella/rhoella#193):
    the resolved record — digits, rounding, cash_digits, cash_rounding —
    from the global currency-fractions.json table. A code the table does
    not list falls to the default record (the TR35 default rule)."""
    if _native_active():
        return _json.loads(_native_call(_NATIVE.currency_fraction, code))
    return Cldr.currency_fraction(code)


def calendar_preference(locale: str = "en-US") -> list | None:
    """The calendar preference list for a locale (rhoella/rhoella#196):
    the territory's ordered list of commonly used CLDR calendars. None
    for a locale the package lacks."""
    if _native_active():
        value = _native_call(_NATIVE.calendar_preference, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.calendar_preference(locale)


def time_data(locale: str = "en-US") -> dict | None:
    """The hour-cycle preference record for a locale (rhoella/rhoella#196):
    {"preferred": ..., "allowed": [...]}. None for a locale the package
    lacks."""
    if _native_active():
        value = _native_call(_NATIVE.time_data, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.time_data(locale)


def day_period_rules(locale: str = "en-US") -> dict | None:
    """The day-period rule tables for a locale (rhoella/rhoella#199): the
    {"format": ..., "selection": ...} record. None for a locale the
    package lacks."""
    if _native_active():
        value = _native_call(_NATIVE.day_period_rules, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.day_period_rules(locale)


def day_period(time: str, locale: str = "en-US", type: str = "format") -> str:
    """The day period for a time of day (rhoella/rhoella#199): a "HH:MM"
    24-hour time mapped through the locale's rule table — the fixed at
    points first, then the covering interval; a locale without a rule
    table takes the TR35 am/pm fallback."""
    if _native_active():
        return _native_call(_NATIVE.day_period, str(time), locale, str(type))
    return Cldr.day_period(time, locale, type)


def unit_preferences(locale: str = "en-US") -> dict | None:
    """The territory unit preference record for a locale
    (rhoella/rhoella#202): category -> usage -> ranked unit list. None for
    a locale the package lacks."""
    if _native_active():
        value = _native_call(_NATIVE.unit_preferences, locale)
        return _json.loads(value) if value is not None else None
    return Cldr.unit_preferences(locale)


def unit_preference(category: str, locale: str = "en-US",
                    usage: str = "default") -> list | None:
    """The ranked unit list for a category and usage (rhoella/rhoella#202);
    a usage name the record lacks truncates at its last dash toward
    "default" (TR35). An unknown category is loud."""
    if _native_active():
        value = _native_call(
            _NATIVE.unit_preference, str(category), locale, str(usage))
        return _json.loads(value) if value is not None else None
    return Cldr.unit_preference(category, locale, usage)


def parent_locale(locale: str = "en-US") -> str:
    """The CLDR parent of a locale (rhoella/rhoella#206): the explicit
    parentLocale override, else the nonlikelyScript rule, else the default
    truncation. Always a string (the chain reaches und)."""
    if _native_active():
        return _native_call(_NATIVE.parent_locale, locale)
    return Cldr.parent_locale(locale)


def collation_parent(locale: str = "en-US") -> str | None:
    """The collation-component parent override of a locale
    (rhoella/rhoella#206), or None."""
    if _native_active():
        return _native_call(_NATIVE.collation_parent, locale)
    return Cldr.collation_parent(locale)


def maximize_locale(locale: str = "en-US") -> str | None:
    """The CLDR likely subtags for a locale (rhoella/rhoella#209): TR35's
    Add Likely Subtags — the most likely full lang-Script-Region form, or
    None when no lookup entry matches."""
    if _native_active():
        return _native_call(_NATIVE.maximize_locale, locale)
    return Cldr.maximize_locale(locale)


def minimize_locale(locale: str = "en-US", favor: str = "region") -> str | None:
    """The CLDR likely subtags minimized (rhoella/rhoella#209): TR35's
    Remove Likely Subtags; favor "region" (default) or "script"."""
    if _native_active():
        return _native_call(_NATIVE.minimize_locale, locale, str(favor))
    return Cldr.minimize_locale(locale, favor)


def list(items, locale: str = "en-US", conj: str = "and",
         style: str = "standard") -> str:
    """Join already-localized items with the locale's baked listPattern
    (the host localizes; rhoella only joins)."""
    if _native_active():
        return _native_call(_NATIVE.list, _json.dumps([item for item in items]), locale, conj, style)
    return Cldr.list(items, locale=locale, conj=conj, style=style)


# The sealed-package loader and the evaluator namespaces (the
# reference's Rhoella::Cldr / Rhoella::Rbnf / Rhoella::PluralRules).
from . import cldr as _cldr_module
from .cldr import (CldrError, LIST_TYPES, load_cldr_data, set_cldr_data,
                   clear_cldr_data)
from .cldr import delimiters as _cldr_delimiters
from .plural_rules import PluralRules, RULES as PLURAL_RULES_OVERRIDE
# The shared number and date pattern engines (rhoella.numberfmt /
# rhoella.datefmt — the Ruby reference's Rhoella::NumberFormat /
# Rhoella::DateFormat): the Fluent NUMBER and
# DATETIME builtins and the MF2 number/date functions (rhoella/rhoella#441).
from . import numberfmt as _number_format  # noqa: E402
from . import datefmt as _date_format  # noqa: E402
from . import segmentation as _segmentation  # noqa: E402
from .rbnf import (Group as RbnfGroup, Rule as RbnfRule, RuleSet as RbnfRuleSet,
                   UnsupportedRuleError, tokenize as rbnf_tokenize)
from . import punctuation as _punctuation_module
from .punctuation import (
    PunctuationError,
    canonical_json as punctuation_canonical_json,
    locales as punctuation_locales,
    metadata as punctuation_metadata,
    profile as punctuation_profile,
    profile_digest as punctuation_profile_digest,
    resolve as punctuation_resolve,
    variants as punctuation_variants,
    verify as punctuation_verify,
)


def punctuation(locale: str, variant: str | None = None, overrides: dict | None = None):
    """The punctuation profile for a locale (rhoella#90): the
    construct-typed l10n config — marks, terminator placement, nesting
    by content, boundary-class spacing. ``variant`` selects one of the
    locale's traditions; the default is the profile's own default
    variant. ``overrides`` (rhoella#103) is the document override tier —
    the FOURTH provenance tier: a String names a whole form from the
    construct's own forms map, an object merges structurally, and
    anything else is the loud miss. Raises rhoella.PunctuationError for
    a locale or variant the profiles lack, naming what is available.
    Config only: the renderer realizes the text."""
    return punctuation_profile(locale, variant, overrides)


Cldr = _cldr_module

# The UCA collation surface (rhoella#38) — the Rust core via PyO3.
from .collation import (collation_compare, collation_search, collation_sort_key,
                         set_cldr_data_dir)
from .punctuation import (
    PunctuationError,
    canonical_json as punctuation_canonical_json,
    locales as punctuation_locales,
    metadata as punctuation_metadata,
    profile as punctuation_profile,
    profile_digest as punctuation_profile_digest,
    resolve as punctuation_resolve,
    variants as punctuation_variants,
    verify as punctuation_verify,
)


# ---------------------------------------------------------------------------
# MessageFormat 2 — the full specification (rhoella/rhoella#269, #405).
# The implementation lives in rhoella.mf2 (the Ruby reference's port);
# these names are the public surface.
# ---------------------------------------------------------------------------
from .mf2 import (  # noqa: E402
    Mf2DataModelError,
    Mf2Issue,
    Mf2SyntaxError,
    mf2_format,
    mf2_format_parts,
)

from .cst import CstStream, cst_diagnostics, cst_parse, cst_print


# ---------------------------------------------------------------------------
# CLDR transforms and unit conversion (rhoella/rhoella#445): the
# implementation lives in rhoella.transforms / rhoella.unit_conversion
# (the Ruby reference's port); these names are the public surface.
# NOTE: importing the transforms submodule binds the package attribute
# rhoella.transforms to the module, so the public function is defined
# after the import.
# ---------------------------------------------------------------------------
from . import transforms as _transforms  # noqa: E402
from . import unit_conversion as _unit_conversion  # noqa: E402


def transforms() -> list:
    """The CLDR transform catalogue (rhoella/rhoella#445): one record
    per baked CLDR transform, sorted by id — id, aliases,
    backward_aliases, source, target, direction, visibility, variant,
    draft and the ``supported`` flag (its rules compile and every
    transform it invokes is supported). 285 of the 380 transforms are
    supported (the rest chain to transforms the package does not
    carry)."""
    return _transforms.listing()


def transform_lookup(id) -> dict | None:
    """Resolve a transform id through the baked alias index
    (rhoella/rhoella#445): CLDR ids, the BCP 47 aliases, the backward
    aliases, the CLDR script-name aliases (Hira-Latin) and the
    predefined operations (NFC/NFD/Lower/Upper/...). Returns
    {"transform": canonical id, "direction": "forward" | "backward",
    "supported": bool}, or None for an unknown id."""
    return _transforms.lookup(id)


def transliterate(text: str, id) -> str:
    """Apply a CLDR transform (or a predefined operation) to text
    (rhoella/rhoella#445). Raises
    rhoella.transforms.UnknownTransformError for an id no alias names
    and rhoella.transforms.UnsupportedTransformError for a known
    transform whose rules are outside the engine's scope."""
    return _transforms.transliterate(text, id)


def convert_unit(value, from_unit, to) -> str:
    """Convert a value between two CLDR unit ids (rhoella/rhoella#445),
    returning the plain decimal String: exact when it terminates, else
    rounded half-up to 15 significant digits. Compound and prefixed
    unit ids are decomposed per the TR35 grammar; ``from_unit`` is the
    Ruby reference's ``from:`` (a Python keyword). Raises
    rhoella.unit_conversion.UnknownUnitError /
    IncompatibleUnitsError; ValueError for a mixed source or a
    malformed value."""
    return _unit_conversion.convert(value, from_unit, to)


def convert_unit_to_parts(value, from_unit, to) -> list:
    """Decompose a value into a chain of target units — a mixed unit
    id (``foot-and-inch``) or a list of unit ids (rhoella/rhoella#445),
    returning [{"unit": ..., "value": ...}]: every part but the last is
    the truncated integer count, the last the remaining exact value."""
    return _unit_conversion.convert_to_parts(value, from_unit, to)


def convert_unit_to_preferred(value, from_unit, locale: str = "en-US",
                              usage: str = "default") -> dict:
    """Apply the locale's unit preferences (rhoella/rhoella#445):
    returns {"unit": selected unit id, "parts": [{"unit": ...,
    "value": ...}]} — the first ranked preference whose geq threshold
    the value reaches (a mixed preferred unit is decomposed into its
    chain); the base unit of the input measure when the locale has no
    record or the quantity has no preference list."""
    return _unit_conversion.convert_to_preferred(
        value, from_unit, locale=locale, usage=usage)


def unit_quantity(unit) -> str | None:
    """The CLDR quantity (unit category) of a unit id
    (rhoella/rhoella#445) — e.g. "kilometer" → "length",
    "mile-per-hour" → "speed" — or None for an unknown id."""
    return _unit_conversion.quantity(unit)


# ---------------------------------------------------------------------------
# Localization workflow toolkit, locale-aware case mapping and the CLDR
# supplementary register (rhoella/rhoella#495, #496, #497, #498).
# NOTE: importing the case_map submodule binds the package attribute
# rhoella.case_map to the module, so the public function of the same
# name is defined after the import.
# ---------------------------------------------------------------------------
from . import case_map as _case_map  # noqa: E402
from . import catalog as _catalog  # noqa: E402


def case_map(text, locale=None, kind="upper") -> str:
    """The locale-aware Unicode 18.0.0 case mapping of text
    (rhoella/rhoella#496): ``kind`` is ``upper``, ``lower``, ``title``
    or ``fold`` (an unknown kind raises ValueError). ``locale`` is
    optional: its language subtag selects the language-specific
    SpecialCasing entries (``tr``, ``az``, ``lt``); None or any other
    locale uses the root mappings. The sealed Unicode 18.0.0 tables
    (casing.json, unicode-properties.json) are the data — the host
    casing functions are never consulted."""
    return _case_map.case_map(text, locale, kind)


def qa_catalog(source_text, target_text, source_locale=None,
               target_locale=None) -> list:
    """Compare an FTL translation catalog with its source
    (rhoella/rhoella#497): returns the deterministic list of finding
    dicts (``code``, ``entry``, ``attribute``, ``detail``, ``side``)
    covering parser diagnostics, missing/extra messages, attributes,
    variables and terms, missing plural arms of the target locale's
    CLDR categories and untranslated (identical-to-source) parts."""
    return _catalog.qa_catalog(source_text, target_text,
                               source_locale=source_locale,
                               target_locale=target_locale)


def diff_catalog(old_text, new_text) -> list:
    """The deterministic changes between two FTL catalog versions
    (rhoella/rhoella#497): added, removed and changed entries — value,
    attributes, variables, terms and plural arms — as dicts with
    ``code``, ``entry``, ``attribute``, ``detail``."""
    return _catalog.diff_catalog(old_text, new_text)


def pseudo_localize(text) -> str:
    """Pseudo-localize a text string (rhoella/rhoella#497): the 52
    ASCII letters map to their accented counterparts; everything else
    (digits, punctuation, non-ASCII text) is unchanged."""
    return _catalog.pseudo_localize(text)


def script_metadata(script) -> dict | None:
    """The CLDR script metadata record for a script code (``Latn``,
    ``Arab``) — rank, age, sample_char, id_usage, rtl, has_case,
    shaping_req, … — or None for an unknown code
    (rhoella/rhoella#498; rhoella-cldr 0.2.58)."""
    return Cldr.script_metadata(script)


def territory_info(territory) -> dict | None:
    """The CLDR territory info record for a territory code (``DE``):
    population, gdp, literacy_percent and the per-language records — or
    None (rhoella/rhoella#498)."""
    return Cldr.territory_info(territory)


def primary_zone(territory) -> str | None:
    """The primary IANA time zone of a territory (``DE`` →
    ``Europe/Berlin``) — only the territories CLDR names carry one;
    None otherwise (rhoella/rhoella#498)."""
    return Cldr.primary_zone(territory)


def calendar_data(calendar) -> dict | None:
    """The CLDR calendar data record for a calendar id (``gregorian``):
    calendar_system, inherit_eras and the eras array — or None
    (rhoella/rhoella#498)."""
    return Cldr.calendar_data(calendar)


def code_mappings(code) -> dict | None:
    """The CLDR code mappings record for a territory or currency code
    (``AD`` → {alpha3, numeric, fips10}, ``ALL`` → {numeric}) — or None
    (rhoella/rhoella#498)."""
    return Cldr.code_mappings(code)


def language_group(group) -> list | None:
    """The member codes of a CLDR language group (``gem`` → the sorted
    member languages and nested subgroup ids), or None for an unknown
    group (rhoella/rhoella#498)."""
    return Cldr.language_group(group)


def language_groups(language) -> list | None:
    """The CLDR language groups a language code belongs to (``en`` →
    ``["gmw"]``), or None for a code no group lists
    (rhoella/rhoella#498)."""
    return Cldr.language_groups(language)

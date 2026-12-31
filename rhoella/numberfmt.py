"""Number formatting engine over the sealed CLDR number data.

Ported from the Ruby reference (``reference/ruby/rhoella/number_format.rb``,
module ``Rhoella::NumberFormat``): the shared engine behind the
MessageFormat 2 number functions (``:number``, ``:integer``, ``:percent``,
``:currency``, ``:offset``) and the Fluent ``NUMBER`` builtin's extended
Intl.NumberFormat option subset (rhoella/rhoella#441). Options are plain
dicts with snake_case keys and string values, the Python port's
convention throughout ``rhoella.mf2``.

The MF2 path (``format`` / ``parts`` / ``plain_digits`` / ``round_value``)
and the Fluent path (``fluent_format``) share the rounding, grouping and
pattern machinery; the differences are deliberate and documented in the
reference's docs/number-format.md:

  * sign placement — the Fluent sign precedes the style prefix
    ("-$1.00", Intl-shaped) unless the locale's currency pattern carries
    a negative subpattern, which supplies its own sign literals;
  * compact default rounding — 2 significant digits when no
    fraction/significant option is given;
  * currency defaults — the currency's minor-unit digits
    (currency-fractions.json; 2 when the table does not list it);
  * currency ``currencyDisplay: "name"`` — the pluralized CLDR currency
    pattern chosen by the rounded number's plural category;
  * loud package lookups — an unknown currency or unit raises CldrError.
"""
from __future__ import annotations

import re
from fractions import Fraction

from . import Error
from ._inspect import inspect as _inspect
from . import cldr as _cldr
from .cldr import CldrError
from .plural_rules import PluralRules

ROUNDING_MODES = ("ceil", "floor", "expand", "trunc", "halfCeil", "halfFloor",
                  "halfExpand", "halfTrunc", "halfEven")
ROUNDING_INCREMENTS = (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000)

# The static en-US defaults for a Fluent NUMBER call that needs no sealed
# package (the rhoella-cldr#1 law: without `locale:` and without a
# data-driven option the package is never touched).
STATIC_EN_DATA = {
    "decimal": ".", "group": ",", "plus": "+", "minus": "-", "percent": "%",
    "decimal_pattern": "#,##0.###", "percent_pattern": "#,##0%",
    "currency_pattern": "¤#,##0.00", "group_size": 3, "min_grouping": 1,
    "locale": None, "digits": None, "scientific_pattern": "#E0",
}

_POW10 = {}


def _pow10(exp):
    """An exact power of ten: an int for exp >= 0, a Fraction otherwise
    (Ruby's 10**exp is exact for a Rational)."""
    if exp >= 0:
        return 10 ** exp
    value = _POW10.get(exp)
    if value is None:
        value = Fraction(1, 10 ** -exp)
        _POW10[exp] = value
    return value


def locale_data(locale, numbering_system=None):
    """The per-locale formatting data from the sealed package: the
    number symbols and patterns of number_format; en-US data when the
    package (or its CLDR build) lacks the locale. ``numbering_system``
    selects the per-system symbol record (numbering-system-symbols) and
    the system's digit table (numbering-systems) for the Fluent NUMBER
    surface; without it the MF2 path is unchanged (ASCII digits)."""
    digits = None
    fmt = None
    if numbering_system:
        try:
            record = _cldr.number_symbols_for(locale, numbering_system)
        except CldrError:
            record = None
        if record:
            fmt = record
        system = _cldr.numbering_system(numbering_system) or {}
        digits = system.get("digits")
    if fmt is None:
        try:
            fmt = _cldr.number_format(locale)
        except CldrError:
            fmt = None
        if fmt is None:
            fmt = _cldr.number_format("en-US")
    record = fmt or {}
    patterns = record.get("patterns") or {}
    symbols = record.get("symbols") or {}
    decimal_pattern = patterns.get("decimal") or record.get("decimal_pattern") or "#,##0.###"
    group_size = (record.get("grouping") or {}).get("primary") or primary_group_size(decimal_pattern)
    try:
        min_grouping = int(record.get("minimum_grouping_digits") or 0)
    except (TypeError, ValueError):
        min_grouping = 0
    return {
        "decimal": symbols.get("decimal") or ".",
        "group": symbols.get("group") or ",",
        "plus": symbols.get("plusSign") or "+",
        "minus": symbols.get("minusSign") or "-",
        "percent": symbols.get("percentSign") or "%",
        "decimal_pattern": decimal_pattern,
        "percent_pattern": patterns.get("percent") or record.get("percent_pattern") or "#,##0%",
        "currency_pattern": patterns.get("currency") or record.get("currency_pattern") or "¤#,##0.00",
        "group_size": group_size,
        "min_grouping": min_grouping if min_grouping > 0 else 1,
        "locale": locale,
        "digits": digits,
    }


def primary_group_size(pattern):
    """The decimal pattern's primary group size ("#,##0.###" → 3; no
    separator → the run length, never grouped unless size <= 0)."""
    int_part = str(pattern).split(".", 1)[0]
    tail = int_part.rsplit(",", 1)[-1]
    return len(tail)


def map_digits(text, data):
    """Map ASCII digits to a numbering system's digit table (the ten
    characters of numbering-systems.json "digits"); a no-op when the
    data carries none (the latn default)."""
    digits = data.get("digits")
    if not digits or len(digits) != 10:
        return text
    return text.translate(str.maketrans("0123456789", digits))


def format(value, options, locale):
    return "".join(text for _, text in build_pieces(value, options, locale))


def parts(value, options, locale):
    return [{"type": kind, "value": text}
            for kind, text in build_pieces(value, options, locale)]


def plain_digits(value, options, locale):
    """The plain (ASCII, ungrouped) decimal digits of the rounded
    value — for exact-match serialization and plural operands."""
    data = locale_data(locale)
    style = options.get("style", "decimal")
    return digits_for(value if value >= 0 else -value, options, style, value < 0, data)


def round_value(value, options, locale):
    """The value rounded as the options direct (used for :integer's
    resolved value)."""
    int_str, frac_str = plain_digits(value, options, locale)
    r = Fraction(int_str + ("." + frac_str if frac_str else ""))
    return -r if value < 0 else r


def build_pieces(value, options, locale):
    data = locale_data(locale)
    style = options.get("style", "decimal")
    v = value * 100 if style == "percent" else value
    negative = v < 0
    mag = -v if negative else v
    int_str, frac_str = digits_for(mag, options, style, negative, data)
    min_int = options.get("minimum_integer_digits")
    min_int = 1 if min_int is None else min_int
    if len(int_str) < min_int:
        int_str = int_str.rjust(min_int, "0")
    if options.get("trailing_zero_display") == "strip_if_integer" and frac_str.strip("0") == "":
        frac_str = ""
    zero = int_str.strip("0") == "" and frac_str.strip("0") == ""
    sign = sign_for(negative, zero, options)
    pos, neg = pattern_for(style, options, data)
    accounting = style == "currency" and options.get("currency_sign") == "accounting"
    pieces = []
    if accounting and negative:
        pieces.append(("literal", "("))
        if pos[0]:
            pieces.append(("literal", pos[0]))
        append_body(pieces, int_str, frac_str, data, options)
        if pos[1]:
            pieces.append(("literal", pos[1]))
        pieces.append(("literal", ")"))
        return pieces
    if negative and sign == "minus" and neg is not None:
        if neg[0]:
            pieces.append(("literal", neg[0]))
        append_body(pieces, int_str, frac_str, data, options)
        if neg[1]:
            pieces.append(("literal", neg[1]))
        return pieces
    if pos[0]:
        pieces.append(("literal", pos[0]))
    if sign == "minus":
        pieces.append(("minusSign", data["minus"]))
    elif sign == "plus":
        pieces.append(("plusSign", data["plus"]))
    append_body(pieces, int_str, frac_str, data, options)
    if pos[1]:
        pieces.append(("literal", pos[1]))
    return pieces


def append_body(pieces, int_str, frac_str, data, options):
    for i, chunk in enumerate(group_chunks(int_str, options, data)):
        if i > 0:
            pieces.append(("group", data["group"]))
        pieces.append(("integer", map_digits(chunk, data)))
    if frac_str:
        pieces.append(("decimal", data["decimal"]))
        pieces.append(("fraction", map_digits(frac_str, data)))


def group_chunks(int_str, options, data):
    ug = options.get("use_grouping") or "auto"
    if ug == "never":
        return [int_str]
    if ug == "always":
        min_group = 1
    elif ug == "min2":
        min_group = 2
    else:
        min_group = data["min_grouping"]
    size = data["group_size"]
    if size is None or size <= 0 or len(int_str) < size + min_group:
        return [int_str]
    chunks = []
    i = len(int_str)
    while i > 0:
        start = max(i - size, 0)
        chunks.insert(0, int_str[start:i])
        i -= size
    return chunks


def sign_for(negative, zero, options):
    sd = options.get("sign_display") or "auto"
    if sd == "always":
        return "minus" if negative else "plus"
    if sd == "except_zero":
        return "minus" if negative else (None if zero else "plus")
    if sd == "never":
        return None
    return "minus" if negative else None


def pattern_for(style, options, data):
    if style == "percent":
        pat = data["percent_pattern"]
    elif style == "currency":
        pat = data["currency_pattern"]
    else:
        pat = data["decimal_pattern"]
    parts_ = pat.split(";", 1)
    pos = expand_pattern(parts_[0], style, options, data)
    neg = expand_pattern(parts_[1], style, options, data) if len(parts_) > 1 else None
    return pos, neg


def expand_pattern(subpattern, style, options, data):
    first = None
    last = None
    for i, c in enumerate(subpattern):
        if c in "0#.,":
            if first is None:
                first = i
            last = i
    if first is None:
        return "", ""
    prefix = subpattern[:first]
    suffix = subpattern[last + 1:]
    if style == "percent":
        prefix = prefix.replace("%", data["percent"])
        suffix = suffix.replace("%", data["percent"])
    elif style == "currency":
        marker = currency_marker(options, data)
        prefix = prefix.replace("¤", marker)
        suffix = suffix.replace("¤", marker)
    return prefix, suffix


def currency_marker(options, data):
    code = options.get("currency") or ""
    display = options.get("currency_display") or "symbol"
    if display == "never":
        return ""
    if display == "code":
        return code
    if display == "name":
        return currency_name(code, data.get("locale")) or code
    if display == "narrow_symbol":
        return currency_symbol(code, data.get("locale"), "narrow")
    return currency_symbol(code, data.get("locale"), "standard")


def currency_symbol(code, locale, form):
    try:
        return _cldr.currency_symbol(code, locale, form) or code
    except Error:
        return code


def currency_name(code, locale):
    try:
        return _cldr.currency_name(code, locale)
    except Error:
        return None


def currency_digits(code):
    try:
        frac = _cldr.currency_fraction(code)
        digits = frac.get("digits") if frac else None
        return 2 if digits is None else int(digits)
    except Error:
        return 2


def default_fraction_digits(style):
    if style in ("percent", "integer"):
        return 0, 0
    if style == "currency":
        return 2, 2
    return 0, 3


def digits_for(mag, options, style, negative, data=None):
    """Round the non-negative magnitude per the options; returns
    (integer_digits, fraction_digits) — no grouping, no sign."""
    mode = options.get("rounding_mode") or "halfExpand"
    priority = options.get("rounding_priority") or "auto"
    default_min, default_max = default_fraction_digits(style)
    mnfd = options.get("minimum_fraction_digits")
    mxfd = options.get("maximum_fraction_digits")
    mnsd = options.get("minimum_significant_digits")
    mxsd = options.get("maximum_significant_digits")
    has_sd = mnsd is not None or mxsd is not None
    increment = options.get("rounding_increment")

    def fraction_digits():
        lo = default_min if mnfd is None else mnfd
        hi = default_max if mxfd is None else mxfd
        if hi < lo:
            hi = lo
        return round_fraction(mag, hi, lo, mode, negative, increment)

    def significant_digits():
        return round_significant(mag, 21 if mxsd is None else mxsd,
                                 1 if mnsd is None else mnsd, mode, negative)

    if priority == "auto":
        return significant_digits() if has_sd else fraction_digits()
    sd = significant_digits()
    fd = fraction_digits()
    more = precision_of(sd) >= precision_of(fd)
    if priority == "more_precision":
        return sd if more else fd
    return fd if more else sd


def precision_of(digits):
    text = (digits[0] + digits[1]).lstrip("0").rstrip("0")
    return len(text)


def round_fraction(mag, max_frac, min_frac, mode, negative, increment):
    inc = increment or 1
    scale = 10 ** max_frac
    scaled = mag * scale
    n = round_to_increment(scaled, inc, mode, negative)
    int_part = n // scale
    frac_part = n % scale
    int_str = str(int_part)
    frac_str = "" if max_frac == 0 else str(frac_part).rjust(max_frac, "0")
    frac_str = frac_str.rstrip("0")
    if len(frac_str) < min_frac:
        frac_str = frac_str.ljust(min_frac, "0")
    return int_str, frac_str


def round_to_increment(x, inc, mode, negative):
    if inc == 1:
        return round_rational(x, mode, negative)
    return round_rational(x / inc, mode, negative) * inc


def round_significant(mag, max_sig, min_sig, mode, negative):
    """Round to at most max_sig significant digits, keeping at least
    min_sig (trailing zeros beyond min_sig are dropped — Intl's default
    significant-digit display: 1.5 with min 3 max 21 → "1.50", not 21
    digits; 123456 with max 2 → "120,000"). A zero magnitude keeps
    min_sig digits ("0.00" for min 3)."""
    if mag == 0:
        return "0", "0" * (min_sig - 1) if min_sig >= 1 else ""

    e = exponent_of(mag)
    scale = max_sig - 1 - e
    scaled = mag * (10 ** scale) if scale >= 0 else mag / (10 ** -scale)
    n = round_rational(scaled, mode, negative)
    if n >= 10 ** max_sig:
        n //= 10
        e += 1
    digits = str(n)
    trimmed = digits.rstrip("0")
    if trimmed == "":
        trimmed = "0"
    if len(trimmed) < min_sig and min_sig <= len(digits):
        trimmed = digits[:min_sig]
    digits = trimmed
    exp10 = e - (len(digits) - 1)
    if exp10 >= 0:
        return digits + "0" * exp10, ""
    if -exp10 >= len(digits):
        return "0", "0" * (-exp10 - len(digits)) + digits
    return digits[:len(digits) + exp10], digits[len(digits) + exp10:]


def exponent_of(mag):
    e = 0
    if mag >= 1:
        while mag >= _pow10(e + 1):
            e += 1
    else:
        while mag < _pow10(e):
            e -= 1
    return e


def round_rational(x, mode, negative):
    """Round the non-negative rational x to an integer in the rounding
    mode; `negative` is the sign of the original value (ceil/floor and
    the half-ceil/half-floor modes care)."""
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


# ---- The Fluent NUMBER pipeline (rhoella/rhoella#441) -----------------------
#
# `fluent_format` is the engine behind the registered Fluent NUMBER()
# builtin: the Intl.NumberFormat option subset Fluent carries (notation /
# compact / signDisplay / style + currency / percent / unit / significant
# digits / numberingSystem) over the sealed CLDR data. The `data` dict
# comes from Functions.number_data: the symbols and patterns of a
# number-symbol record plus "locale", "digits" (the numbering system's
# ten characters, or None) and "scientific_pattern".

def fluent_format(value, options, data, negative_zero=False):
    explicit_rounding = any(options.get(k) is not None for k in (
        "minimum_fraction_digits", "maximum_fraction_digits",
        "minimum_significant_digits", "maximum_significant_digits"))
    options = fluent_effective_options(options)
    style = options.get("style") or "decimal"
    v = value * 100 if style == "percent" else value
    notation = options.get("notation") or "standard"
    if notation in ("scientific", "engineering"):
        core = fluent_scientific_core(v, options, data, notation, negative_zero)
    elif notation == "compact":
        core = fluent_compact_core(v, options, data, negative_zero, explicit_rounding)
    else:
        core = fluent_decimal_core(v, options, data, negative_zero)
    if style == "unit":
        return fluent_unit_format(core, options, data)
    return assemble_core(core, options, data, style)


def fluent_effective_options(options):
    """Fill the style's default fraction digits unless significant-digit
    options are present (significant digits take precedence, Intl's
    roundingPriority "auto")."""
    o = dict(options)
    if (o.get("minimum_significant_digits") is not None
            or o.get("maximum_significant_digits") is not None):
        return o
    if o.get("style") == "currency":
        digits = currency_digits(o.get("currency"))
        lo = o.get("minimum_fraction_digits")
        hi = o.get("maximum_fraction_digits")
        lo = digits if lo is None else lo
        hi = digits if hi is None else hi
    else:
        lo = o.get("minimum_fraction_digits")
        hi = o.get("maximum_fraction_digits")
        lo = 0 if lo is None else lo
        if hi is None:
            hi = 0 if o.get("style") == "percent" else 3
    if hi < lo:
        hi = lo
    o["minimum_fraction_digits"] = lo
    o["maximum_fraction_digits"] = hi
    return o


def fluent_decimal_core(value, options, data, negative_zero):
    negative = value < 0 or (value == 0 and negative_zero)
    mag = -value if value < 0 else value
    int_str, frac_str = digits_for(mag, options, "decimal", negative, data)
    min_int = options.get("minimum_integer_digits")
    min_int = 1 if min_int is None else min_int
    if len(int_str) < min_int:
        int_str = int_str.rjust(min_int, "0")
    zero = int_str.strip("0") == "" and frac_str.strip("0") == ""
    return {"int": int_str, "frac": frac_str, "negative": negative,
            "zero": zero, "prefix": "", "suffix": ""}


def fluent_scientific_core(value, options, data, notation, negative_zero):
    negative = value < 0 or (value == 0 and negative_zero)
    mag = -value if value < 0 else value
    exp = 0
    mant = Fraction(0)
    if mag != 0:
        e = exponent_of(mag)
        exp = (e // 3) * 3 if notation == "engineering" else e
        mant = mag / _pow10(exp)
    int_str, frac_str = digits_for(mant, options, "decimal", negative, data)
    limit = 1000 if notation == "engineering" else 10
    step = 3 if notation == "engineering" else 1
    for _ in range(8):
        rounded = Fraction(int_str + ("." + frac_str if frac_str else ""))
        if rounded < limit:
            break
        exp += step
        mant = mag / _pow10(exp)
        int_str, frac_str = digits_for(mant, options, "decimal", negative, data)
    mant_prefix, mant_suffix, exp_text = scientific_affixes(data, exp)
    zero = int_str.strip("0") == "" and frac_str.strip("0") == ""
    return {"int": int_str, "frac": frac_str, "negative": negative, "zero": zero,
            "prefix": mant_prefix, "suffix": mant_suffix + exp_text}


def scientific_affixes(data, exp):
    """The scientific pattern from number-patterns.json: a mantissa
    placeholder "#" and an exponent part after "E" (e.g. "#E0", or the
    CLDR 49 bracket-wrapped "[#E0]" form for gu/hi/mr, whose brackets
    are normalised away; a pattern without "E" — lo's "#" — takes the
    root "#E0"). Returns (mantissa prefix, mantissa suffix, exponent
    component)."""
    pattern = str(data.get("scientific_pattern") or "")
    if pattern == "":
        pattern = "#E0"
    if len(pattern) > 2 and pattern.startswith("[") and pattern.endswith("]"):
        pattern = pattern[1:-1]
    if "E" not in pattern:
        pattern = "#E0"
    idx = pattern.index("E")
    mant_part = pattern[:idx]
    exp_part = pattern[idx + 1:]
    hash_index = mant_part.find("#")
    if hash_index < 0:
        hash_index = 0
    mant_prefix = mant_part[:hash_index]
    mant_suffix = mant_part[hash_index + 1:]
    m = re.match(r"\A([^0]*)(0+)(.*)\Z", exp_part, re.S)
    if m:
        exp_prefix = m.group(1)
        exp_zeros = len(m.group(2))
        exp_suffix = m.group(3) or ""
    else:
        exp_prefix = exp_part
        exp_zeros = 1
        exp_suffix = ""
    plus = "+" in exp_prefix
    exp_prefix = exp_prefix.replace("+", "")
    sign = data["minus"] if exp < 0 else (data["plus"] if plus else "")
    digits = map_digits(str(abs(exp)).rjust(exp_zeros, "0"), data)
    return mant_prefix, mant_suffix, f"E{exp_prefix}{sign}{digits}{exp_suffix}"


def fluent_compact_core(value, options, data, negative_zero, explicit_rounding):
    negative = value < 0 or (value == 0 and negative_zero)
    mag = -value if value < 0 else value
    locale = data.get("locale") or "en-US"
    compact_style = str(options.get("compact_display") or "short")
    try:
        formats = _cldr.compact_decimal_formats(locale)
    except Error:
        formats = None
    table = formats.get(compact_style) if formats else None
    if not table:
        return fluent_decimal_core(value, options, data, negative_zero)

    c_opts = options
    if not explicit_rounding:
        c_opts = dict(options)
        c_opts["minimum_significant_digits"] = 1
        c_opts["maximum_significant_digits"] = 2

    int0, frac0 = digits_for(mag, c_opts, "decimal", negative, data)
    rounded = Fraction(int0 + ("." + frac0 if frac0 else ""))
    if rounded == 0 or rounded < 1000:
        return fluent_decimal_core(value, c_opts, data, negative_zero)

    keys = sorted(int(k) for k in table if k.lstrip("-").isdigit() and int(k) > 0)
    if not keys:
        return fluent_decimal_core(value, c_opts, data, negative_zero)

    exp = exponent_of(rounded)
    key = None
    for k in reversed(keys):
        if len(str(k)) - 1 <= exp:
            key = k
            break
    if key is None:
        key = keys[0]
    max_key_exp = len(str(keys[-1])) - 1

    while True:
        other = _cldr.compact_decimal_pattern(locale, key, count="other", style=compact_style)
        if other is None or plain_compact(other):
            return fluent_decimal_core(value, c_opts, data, negative_zero)

        parsed = parse_compact_pattern(other)
        d0 = 1 if parsed["zeros"] == 0 else parsed["zeros"]
        divisor = key // (10 ** (d0 - 1))
        scaled = mag / divisor
        int_s, frac_s = digits_for(scaled, c_opts, "decimal", negative, data)
        scaled_r = Fraction(int_s + ("." + frac_s if frac_s else ""))
        if scaled_r >= 10 ** d0:
            key_exp = len(str(key)) - 1
            if key_exp < max_key_exp:
                nxt = None
                for k in keys:
                    if len(str(k)) - 1 > key_exp:
                        nxt = k
                        break
                key = nxt if nxt is not None else key * 10
            else:
                key *= 10
            continue

        scaled_str = int_s if frac_s == "" else f"{int_s}.{frac_s}"
        entry = table.get(str(key))
        if (not negative) and scaled_r == 1 and entry and entry.get("1"):
            count = "1"
        else:
            count = PluralRules.category(scaled_str, locale)
        pattern = _cldr.compact_decimal_pattern(locale, key, count=count, style=compact_style)
        if pattern is None:
            pattern = other
        parsed = parse_compact_pattern(pattern)
        if parsed["zeros"] == 0:
            literal = parsed["prefix"] + parsed["suffix"]
            return {"int": "", "frac": "", "negative": negative, "zero": False,
                    "prefix": "", "suffix": literal}
        if parsed["zeros"] != d0:
            divisor = key // (10 ** (parsed["zeros"] - 1))
            scaled = mag / divisor
            int_s, frac_s = digits_for(scaled, c_opts, "decimal", negative, data)
        min_int = options.get("minimum_integer_digits")
        min_int = 1 if min_int is None else min_int
        if len(int_s) < min_int:
            int_s = int_s.rjust(min_int, "0")
        zero = int_s.strip("0") == "" and frac_s.strip("0") == ""
        return {"int": int_s, "frac": frac_s, "negative": negative, "zero": zero,
                "prefix": parsed["prefix"], "suffix": parsed["suffix"]}


def plain_compact(pattern):
    """The "0"-only compact pattern means the locale does not abbreviate
    at this magnitude (de short 1000..100000): the number formats in the
    plain decimal style instead."""
    parsed = parse_compact_pattern(pattern)
    return parsed["zeros"] > 0 and parsed["prefix"] == "" and parsed["suffix"] == ""


def parse_compact_pattern(pattern):
    """Parse a CLDR compact decimal pattern: strip apostrophe quoting
    ("0 Mio'.'" → "0 Mio."), then the run of zeros is the digit
    placeholder with literal prefix/suffix around it. A pattern with no
    zeros (fr long "mille") is a pure literal."""
    out = []
    s = str(pattern)
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "'":
            if i + 1 < len(s) and s[i + 1] == "'":
                out.append("'")
                i += 2
            else:
                j = s.find("'", i + 1)
                if j == -1:
                    j = len(s)
                out.append(s[i + 1:j])
                i = j + 1
        else:
            out.append(ch)
            i += 1
    text = "".join(out)
    m = re.match(r"\A([^0]*)(0+)(.*)\Z", text, re.S)
    if not m:
        return {"prefix": text, "suffix": "", "zeros": 0}
    return {"prefix": m.group(1), "suffix": m.group(3) or "", "zeros": len(m.group(2))}


def assemble_core(core, options, data, style):
    negative = core["negative"]
    zero = core["zero"]
    sign = sign_for(negative, zero, options)
    if style == "currency" and (options.get("currency_display") or "symbol") == "name":
        return assemble_currency_name(core, options, data, sign)

    prefix = ""
    suffix = ""
    if style in ("percent", "currency"):
        pos, neg = pattern_for(style, options, data)
        if negative and neg is not None and sign == "minus":
            prefix, suffix = neg
            sign = None
        else:
            prefix, suffix = pos

    pieces = []
    if sign:
        pieces.append(data["minus"] if sign == "minus" else data["plus"])
    if prefix:
        pieces.append(prefix)
    if core.get("prefix"):
        pieces.append(core["prefix"])
    body = []
    append_body(body, core["int"], core["frac"], data, options)
    pieces.extend(text for _, text in body)
    if core.get("suffix"):
        pieces.append(core["suffix"])
    if suffix:
        pieces.append(suffix)
    return "".join(pieces)


def assemble_currency_name(core, options, data, sign):
    locale = data.get("locale") or "en-US"
    code = str(options.get("currency") or "")
    count = core["int"] if core["frac"] == "" else f"{core['int']}.{core['frac']}"
    pattern = _cldr.currency_pattern(code, count, locale)
    if pattern is None:
        raise CldrError(f"no currency pattern for {_inspect(code)} in {_inspect(locale)}")
    pieces = []
    if sign:
        pieces.append(data["minus"] if sign == "minus" else data["plus"])
    body = []
    append_body(body, core["int"], core["frac"], data, options)
    pieces.extend(text for _, text in body)
    number = "".join(pieces)
    return pattern.replace("{0}", number)


def fluent_unit_format(core, options, data):
    """The unit style: the number core (with its sign, grouping, digits
    and any notation decoration) fills the unit pattern's {0}; the
    plural category comes from the formatted number (the compact /
    scientific mantissa for those notations)."""
    locale = data.get("locale") or "en-US"
    number = assemble_core(core, options, data, "decimal")
    count = core["int"] if core["frac"] == "" else f"{core['int']}.{core['frac']}"
    if count == "":
        count = "0"
    form = str(options.get("unit_display") or "short")
    unit_id = resolve_unit_id(str(options.get("unit") or ""), locale, form)
    pattern = _cldr.unit_pattern(unit_id, count, locale, form)
    if pattern is None:
        raise CldrError(f"no unit pattern for {_inspect(options.get('unit'))} in {_inspect(locale)}")
    return pattern.replace("{0}", number)


def resolve_unit_id(unit, locale, form):
    """A Fluent NUMBER `unit:` names the CLDR core unit identifier
    (Intl-style: "kilometer", "kilometer-per-hour", "megabyte"); the
    baked ids carry the category prefix (length-kilometer,
    speed-kilometer-per-hour, digital-megabyte). The exact id wins;
    otherwise the unique id ending in "-<name>". Anything else passes
    through to the loud unknown-unit error."""
    ids = _cldr.unit_ids(locale, form)
    if unit in ids:
        return unit
    matches = []
    for id_ in ids:
        parts = id_.split("-", 1)
        if len(parts) > 1 and parts[1] == unit:
            matches.append(id_)
    return matches[0] if len(matches) == 1 else unit

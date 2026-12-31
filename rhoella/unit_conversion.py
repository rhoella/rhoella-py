"""CLDR unit conversion — rhoella/rhoella#445.

Converts quantities between CLDR unit identifiers from the sealed
conversion tables (rhoella-cldr data/unit-conversion.json: the SI/IEC
prefixes, the unit quantities and base units, the 157 convertUnit
factors and offsets with their raw expressions, the unit-id components
and the deprecated unit aliases) and applies the locale's unit
preferences (data/unit-preferences.json) to pick the preferred unit for
a quantity and usage (TR35 Part 6, Unit Conversion and Unit
Preferences). Ported from the Ruby reference
(reference/ruby/rhoella/unit_conversion.rb), the arbiter.

The conversion to the base unit is ``value × factor + offset``, back
``(base − offset) / factor`` (a missing factor is 1, a missing offset
0). Compound unit ids are decomposed per the TR35 unit grammar into
their single units (with prefixes, power tokens ``square-`` / ``cubic-``
/ ``powN-``, unit constants like ``100``, and the ``per`` denominator)
and reduced to a dimension vector of the base units; two units are
convertible when their dimension vectors are equal. The deprecated unit
ids are resolved through the unit alias table first. The one special
conversion, beaufort, uses the Beaufort wind scale
``v = 0.836 × B^(3/2)`` m/s (evaluated in double precision and rounded
to 12 significant digits).

Arithmetic is exact rational (fractions.Fraction; the decimal
factor/offset strings are read as exact decimals). The result is a
plain decimal string: the exact decimal when it terminates, otherwise
rounded half-up to 15 significant digits (12 for the floating-point
beaufort conversion), with no exponent and trailing zeros stripped.

== Mixed units

A mixed unit id (``foot-and-inch``, ``minute-and-second``,
``pound-and-ounce``) is a chain of units of the same dimension, largest
first. convert_to_parts decomposes the value: every part but the last
is the truncated (toward zero) integer count, the last carries the
remaining exact value; the sign is applied to each part.

== Preferences

convert_to_preferred derives the quantity from the input unit, looks
the locale's ranked preference list for the quantity and usage (TR35
usage truncation through the baked unit_preference), and returns the
first ranked unit whose threshold ``geq`` (given in the candidate's
largest unit; implicit 0 for the last candidate and 1 otherwise;
compared against the absolute value in base units) the value reaches.
A mixed candidate is decomposed into its chain. When the locale has no
record or the quantity has no preference list the base unit of the
input measure is returned.

Surfaces (rhoella/__init__.py): convert_unit, convert_unit_to_parts,
convert_unit_to_preferred and unit_quantity. Parsed unit ids and the
factor-expression / quantity tables live in the Context layer
(./context.py, the unit_conversion store), dropped with the data they
were compiled from on set_cldr_data / clear_cldr_data.
"""
from __future__ import annotations

import math
import re
from fractions import Fraction

from . import Error as _RhoellaError
from . import cldr as _cldr
from .context import Context


class Error(_RhoellaError):
    pass


class UnknownUnitError(Error):
    pass


class IncompatibleUnitsError(Error):
    pass


class Parsed:
    """A parsed unit id: its dimension vector, factor, offset, special
    conversion and — for a mixed unit id — the parsed chain parts."""

    __slots__ = ("id", "dims", "factor", "offset", "special", "parts")

    def __init__(self, id, dims, factor, offset, special, parts):
        self.id = id
        self.dims = dims
        self.factor = factor
        self.offset = offset
        self.special = special
        self.parts = parts


def _artifact():
    return _cldr.unit_conversion()


def _memo(key, compute):
    store = Context.unit_conversion
    if key not in store:
        store[key] = compute()
    return store[key]


def _cbrt(x):
    cbrt = getattr(math, "cbrt", None)
    if cbrt is not None:
        return cbrt(x)
    if x == 0:
        return 0.0
    y = abs(x) ** (1.0 / 3.0)
    # one Newton refinement step for the correctly-rounded C cbrt
    y = y - (y * y * y - abs(x)) / (3.0 * y * y)
    return math.copysign(y, x)


# --- the public surfaces ------------------------------------------------------


def convert(value, from_unit, to):
    """Convert a value between two unit ids; returns the decimal
    String."""
    f = _parse(from_unit)
    if f.parts:
        raise _mixed_from_error(from_unit)

    t = _parse(to)
    if t.parts:
        raise _mixed_to_error(to)

    r = _convert_parsed(_to_rational(value), f, t)
    return _format_number(r)


def convert_to_parts(value, from_unit, to):
    """Decompose a value into a chain of target units (a mixed unit id
    or a list of unit ids), returning [{"unit": ..., "value": ...}]."""
    f = _parse(from_unit)
    if f.parts:
        raise _mixed_from_error(from_unit)

    units = _to_units(to)
    if not units:
        raise UnknownUnitError(f"no target units for {to!r}")

    r = _to_rational(value)
    if len(units) == 1:
        t = _parse(units[0])
        if t.parts:
            raise _mixed_to_error(units[0])
        return [{"unit": units[0],
                 "value": _format_number(_convert_parsed(r, f, t))}]

    parts = []
    rem = r
    rem_unit = f
    for idx, uid in enumerate(units):
        t = _parse(uid)
        if t.parts:
            raise _mixed_to_error(uid)

        v = _convert_parsed(rem, rem_unit, t)
        if idx < len(units) - 1:
            if not isinstance(v, Fraction):
                raise IncompatibleUnitsError(
                    "no mixed chain on a non-linear unit")
            n = int(v)  # Rational#truncate: toward zero
            parts.append({"unit": uid,
                          "value": _format_decimal(Fraction(n))})
            rem = v - n
            rem_unit = t
        else:
            parts.append({"unit": uid, "value": _format_number(v)})
    return parts


def convert_to_preferred(value, from_unit, locale="en-US", usage="default"):
    """Apply the locale's unit preferences: returns {"unit": selected
    unit id, "parts": [{"unit": ..., "value": ...}]}."""
    f = _parse(from_unit)
    if f.parts:
        raise _mixed_from_error(from_unit)

    r = _to_rational(value)
    u = _usage_string(usage)
    quantity = _quantity_for_dims(f.dims)
    base_id, base_parsed = _base_unit_for(quantity, f)
    category = (quantity is not None
                and quantity in _cldr.UNIT_PREFERENCE_CATEGORIES)
    prefs = (_cldr.unit_preference(quantity, locale, usage=u)
             if category else None)
    if not prefs:
        return _preferred_fallback(r, f, base_id, base_parsed)

    base_value = _convert_parsed(r, f, base_parsed)
    v = (abs(base_value) if isinstance(base_value, Fraction)
         else abs(Fraction(str(base_value))))
    chosen = _choose_candidate(prefs, v, base_parsed, base_id)
    if chosen is None:
        return _preferred_fallback(r, f, base_id, base_parsed)

    if "-and-" in chosen:
        return {"unit": chosen,
                "parts": convert_to_parts(r, from_unit, chosen.split("-and-"))}

    t = _parse(chosen)
    if t.dims != f.dims:
        raise IncompatibleUnitsError(
            f"preferred unit {chosen!r} is not convertible from {from_unit!r}")
    return {"unit": chosen,
            "parts": [{"unit": chosen,
                       "value": _format_number(_convert_parsed(r, f, t))}]}


def quantity(unit):
    """The quantity (CLDR unit category) of a unit id — e.g. "kilometer"
    → "length", "mile-per-hour" → "speed" — or None for an unknown id
    or a unit with no quantity."""
    try:
        p = _parse(unit)
        return _quantity_for_dims(p.dims)
    except UnknownUnitError:
        return None


# --- unit id parsing ----------------------------------------------------------


def _parse(unit):
    id_ = ("" if unit is None else str(unit)).strip()
    if not id_:
        raise UnknownUnitError(f"unknown unit {unit!r}")

    id_ = _resolve_alias(id_)
    if not id_:
        raise UnknownUnitError(f"unknown unit {unit!r}")

    if "-and-" in id_:
        chain = [_parse_core(part) for part in id_.split("-and-")]
        if any(p is None for p in chain):
            raise UnknownUnitError(f"unknown unit {unit!r}")
        dims = chain[0].dims
        if not all(p.dims == dims and p.special is None for p in chain):
            raise IncompatibleUnitsError(
                f"the mixed unit {unit!r} combines units that are not convertible")
        return Parsed(id_, dims, None, None, None, chain)

    parsed = _parse_core(id_)
    if parsed is None:
        raise UnknownUnitError(f"unknown unit {unit!r}")
    return parsed


# --- number parsing / formatting ----------------------------------------------


def unit_factor(entry):
    """The exact rational factor of a convertUnit row: the raw CLDR
    expression evaluated as a rational (TR35: ``*`` binds tighter than
    ``/``, so a * b / c * d is (a * b) / (c * d)), else the baked
    decimal."""
    expr = entry.get("factor_expression")
    v = _expr_value(expr) if expr else None
    return v if v is not None else Fraction(str(entry.get("factor") or "1"))


def unit_offset(entry):
    if not entry.get("offset"):
        return Fraction(0)
    expr = entry.get("offset_expression")
    v = _expr_value(expr) if expr else None
    return v if v is not None else Fraction(str(entry["offset"]))


def _expr_value(expr):
    cache = Context.unit_conversion.setdefault("exprs", {})
    if expr not in cache:
        cache[expr] = _eval_expr(expr, cache)
    return cache[expr]


_TOKEN_RE = re.compile(
    r"[*/]|[0-9]+(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]+)?|[A-Za-z_][A-Za-z0-9_]*|[^\s*/]+")
_NUMBER_RE = re.compile(r"[0-9]+(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]+)?")


def _eval_expr(expr, cache):
    """Evaluate a CLDR unit-expression as an exact Fraction over the
    constants table (numbers may carry an E exponent). None when the
    grammar is not understood."""
    tokens = _TOKEN_RE.findall(str(expr))
    if not tokens:
        return None

    num = Fraction(1)
    den = Fraction(1)
    in_den = False
    expect_factor = True
    try:
        for t in tokens:
            if t == "*":
                if expect_factor:
                    return None
                expect_factor = True
            elif t == "/":
                if expect_factor:
                    return None
                in_den = True
                expect_factor = True
            else:
                if not expect_factor:
                    return None
                if _NUMBER_RE.fullmatch(t):
                    v = Fraction(t)
                else:
                    v = _const_value(t, cache)
                if v is None:
                    return None
                if in_den:
                    den *= v
                else:
                    num *= v
                expect_factor = False
        if expect_factor:
            return None
        return num / den
    except (ValueError, ZeroDivisionError, TypeError):
        return None


def _const_value(name, cache):
    consts = _artifact().get("constants") or {}
    c = consts.get(name)
    if c is None:
        return None
    if c.get("expression") and name not in c["expression"]:
        e = c["expression"]
        if e not in cache:
            cache[e] = _eval_expr(e, cache)
        v = cache[e]
        if v is not None:
            return v
    return Fraction(str(c["value"])) if c.get("value") else None


def _to_rational(value):
    """A numeric value as an exact Fraction: an int, a Fraction, a float
    (via its shortest round-trip decimal) or a decimal string."""
    if isinstance(value, bool):
        raise ValueError(f"not a number: {value!r}")
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, Fraction):
        return value
    if isinstance(value, float):
        return Fraction(str(value))
    if isinstance(value, str):
        try:
            return Fraction(value.strip())
        except (ValueError, ZeroDivisionError):
            raise ValueError(f"not a decimal number: {value!r}") from None
    try:
        return Fraction(value)
    except (TypeError, ValueError):
        raise ValueError(f"not a number: {value!r}") from None


def _format_decimal(r, sig=15):
    """Format a Fraction as a plain decimal string: exact when it
    terminates, else rounded half-up to ``sig`` significant digits."""
    if r == 0:
        return "0"

    sign = "-" if r < 0 else ""
    a = abs(r)
    e = len(str(a.numerator)) - len(str(a.denominator))
    while a < Fraction(10) ** e:
        e -= 1
    while a >= Fraction(10) ** (e + 1):
        e += 1
    scale = sig - 1 - e
    scaled = a * Fraction(10) ** scale
    q, rem = divmod(scaled.numerator, scaled.denominator)
    n = q + 1 if rem * 2 >= scaled.denominator else q
    return sign + _render_plain(n, scale)


def _render_plain(n, scale):
    digits = str(n)
    if scale <= 0:
        return digits + "0" * (-scale)
    if len(digits) <= scale:
        out = "0." + "0" * (scale - len(digits)) + digits
    else:
        out = digits[:-scale] + "." + digits[-scale:]
    out = re.sub(r"0+$", "", out)
    if out.endswith("."):
        out = out[:-1]
    return out


def _format_number(x):
    if isinstance(x, Fraction):
        return _format_decimal(x)
    return _format_decimal(Fraction(str(x)), sig=12)


# --- internals ----------------------------------------------------------------


def _resolve_alias(id_):
    """The alias table closure: deprecated ids map to their replacement."""
    aliases = _artifact().get("unit_aliases") or {}
    for _ in range(10):
        entry = aliases.get(id_)
        if entry is None:
            break
        if entry["replacement"] == id_:
            break
        id_ = entry["replacement"]
    return id_


def _usage_string(usage):
    u = "" if usage is None else str(usage)
    aliases = _artifact().get("usage_aliases") or {}
    for _ in range(10):
        entry = aliases.get(u)
        if entry is None:
            break
        if entry["replacement"] == u:
            break
        u = entry["replacement"]
    return u


def _parse_core(id_):
    """Parse a core (non-mixed) unit id into dims / factor / offset /
    special. Returns None for an unknown id."""
    units = _artifact()["units"]
    if id_ in units:
        entry = units[id_]
        base_id = entry["base_unit"]
        dims = _dims_of(base_id)
        if dims is None:
            return None

        if entry.get("special"):
            return Parsed(id_, dims, None, None, entry["special"], None)

        factor = unit_factor(entry)
        offset = unit_offset(entry)
        return Parsed(id_, dims, factor, offset, None, None)

    chunks = id_.split("-per-")
    if id_.startswith("per-"):
        num_tokens = []
        den_tokens = id_[4:].split("-")
    elif len(chunks) > 1:
        num_tokens = chunks[0].split("-")
        den_tokens = []
        for c in chunks[1:]:
            den_tokens.extend(c.split("-"))
    else:
        num_tokens = id_.split("-")
        den_tokens = []
    dims = {}
    factor = Fraction(1)
    special = None

    for side, tokens in enumerate((num_tokens, den_tokens)):
        sign = 1 if side == 0 else -1
        i = 0
        while i < len(tokens):
            t = tokens[i]
            if t == "":
                i += 1
                continue

            power = 1
            if t == "square":
                power = 2
                i += 1
                t = tokens[i] if i < len(tokens) else None
            elif t == "cubic":
                power = 3
                i += 1
                t = tokens[i] if i < len(tokens) else None
            else:
                m = re.fullmatch(r"pow(\d+)", t)
                if m:
                    power = int(m.group(1))
                    i += 1
                    t = tokens[i] if i < len(tokens) else None
            if t is None:
                return None

            if _constant_token(t) and t not in units:
                cf = _constant_value(t)
                factor *= cf ** (sign * power)
                i += 1
                continue

            found = _match_unit(tokens, i)
            if found is None:
                return None

            key, next_i, prefix_factor = found
            entry = units[key]
            base_id = entry["base_unit"]
            entry_dims = _dims_of(base_id)
            if entry_dims is None:
                return None

            exponent = sign * power
            for atom, e in entry_dims.items():
                dims[atom] = dims.get(atom, 0) + exponent * e
            uf = unit_factor(entry)
            factor *= (prefix_factor * uf) ** exponent
            if entry.get("special"):
                if (exponent == 1 and prefix_factor == 1
                        and len(num_tokens) == 1 and not den_tokens):
                    special = entry["special"]
            i = next_i

    dims = {k: v for k, v in dims.items() if v != 0}
    return Parsed(id_, dims, factor, Fraction(0), special, None)


def _constant_token(t):
    return re.fullmatch(r"[1-9][0-9]*(?:e[1-9][0-9]*)?", t) is not None


def _constant_value(t):
    mantissa, _, exp = t.partition("e")
    return Fraction(int(mantissa)) * (Fraction(10) ** int(exp)) if exp else \
        Fraction(int(mantissa))


def _match_unit(tokens, i):
    """Match one single unit at tokens[i]: the longest hyphen-joined
    units key (fluid-ounce, pound-force, ...), a plain key, or a
    prefixed key (kilometer = kilo + meter)."""
    units = _artifact()["units"]
    for ln in range(len(tokens) - i, 0, -1):
        joined = "-".join(tokens[i:i + ln])
        if joined in units:
            return joined, i + ln, Fraction(1)

    t = tokens[i]
    if t in units:
        return t, i + 1, Fraction(1)

    for pname, prec in _prefixes().items():
        if t.startswith(pname) and len(t) > len(pname):
            rest = t[len(pname):]
            if rest in units:
                if "power10" in prec:
                    pf = Fraction(10) ** prec["power10"]
                else:
                    pf = Fraction(2) ** prec["power2"]
                return rest, i + 1, pf
    return None


def _prefixes():
    def build():
        pairs = sorted(_artifact()["prefixes"].items(),
                       key=lambda kv: -len(kv[0]))
        return dict(pairs)

    return _memo("prefixes", build)


def _dims_key(dims):
    return tuple(sorted(dims.items()))


def _dims_of(base_id):
    """The dimension vector of a base-unit id (an atom sequence with
    power tokens and ``per``): {atom: integer exponent}."""
    cache = Context.unit_conversion.setdefault("dims", {})
    if base_id in cache:
        return cache[base_id]
    units = _artifact()["units"]
    dims = {}
    sign = 1
    tokens = base_id.split("-")
    i = 0
    ok = True
    while i < len(tokens):
        t = tokens[i]
        if t == "per":
            sign = -1
            i += 1
            continue
        power = 1
        if t == "square":
            power = 2
            i += 1
            t = tokens[i] if i < len(tokens) else None
        elif t == "cubic":
            power = 3
            i += 1
            t = tokens[i] if i < len(tokens) else None
        else:
            m = re.fullmatch(r"pow(\d+)", t)
            if m:
                power = int(m.group(1))
                i += 1
                t = tokens[i] if i < len(tokens) else None
        if t is None or t not in units or units[t]["base_unit"] != t:
            ok = False
            break
        dims[t] = dims.get(t, 0) + sign * power
        i += 1
    dims = {k: v for k, v in dims.items() if v != 0}
    result = dims if ok else None
    cache[base_id] = result
    return result


def _quantity_for_dims(dims):
    """Quantity name for a dimension vector, or None."""
    key = _dims_key(dims)

    def build():
        h = {}
        for qname, q in _artifact()["quantities"].items():
            d = _dims_of(q["base_unit"])
            if d is not None:
                k = _dims_key(d)
                if k not in h:
                    h[k] = qname
        return h

    return _memo("quantities", build).get(key)


def _base_unit_for(quantity, from_parsed):
    if quantity is not None:
        q = _artifact()["quantities"][quantity]
        base_id = q["base_unit"]
        return base_id, _parse(base_id)
    base_id = _canonical_base_unit(from_parsed.dims)
    return base_id, _parse(base_id)


def _canonical_base_unit(dims):
    key = _dims_key(dims)

    def build():
        h = {}
        for bid in _artifact()["base_units"]:
            d = _dims_of(bid)
            if d is not None:
                k = _dims_key(d)
                if k not in h:
                    h[k] = bid
        return h

    table = _memo("base_units", build)
    if key in table:
        return table[key]

    num = []
    den = []
    for atom, exp in sorted(dims.items()):
        lst = num if exp > 0 else den
        n = abs(exp)
        if n == 1:
            prefix = ""
        elif n == 2:
            prefix = "square-"
        elif n == 3:
            prefix = "cubic-"
        else:
            prefix = f"pow{n}-"
        lst.append(f"{prefix}{atom}")
    out = "-".join(num)
    if out:
        out += "-"
    return out + "per-" + "-".join(den)


def _preferred_fallback(r, f, base_id, base_parsed):
    return {"unit": base_id,
            "parts": [{"unit": base_id,
                       "value": _format_number(
                           _convert_parsed(r, f, base_parsed))}]}


def _choose_candidate(prefs, v, base_parsed, base_id):
    """The first ranked candidate whose threshold the base-unit value
    reaches (absolute value), or None when none does."""
    for idx, cand in enumerate(prefs):
        uid = str(cand["unit"])
        if "geq" in cand:
            geq = Fraction(str(cand["geq"]))
        elif idx == len(prefs) - 1:
            geq = Fraction(0)
        else:
            geq = Fraction(1)
        largest = uid.split("-and-")[0] if "-and-" in uid else uid
        try:
            t = _parse(largest)
            if t.dims != base_parsed.dims:
                continue
            threshold = _convert_parsed(geq, t, base_parsed)
            if v >= threshold:
                return uid
        except Error:
            continue
    return None


def _convert_parsed(value, from_, to):
    if from_.dims != to.dims:
        raise IncompatibleUnitsError(
            f"{from_.id!r} and {to.id!r} are not convertible")

    if from_.special == "beaufort" or to.special == "beaufort":
        return _convert_beaufort(value, from_, to)

    base = value * from_.factor + from_.offset
    return (base - to.offset) / to.factor


def _convert_beaufort(value, from_, to):
    """The Beaufort wind scale: v(m/s) = 0.836 × B^(3/2)."""
    if from_.special == "beaufort" and to.special == "beaufort":
        return value

    if from_.special == "beaufort":
        b = float(value)
        if b < 0:
            raise Error("the Beaufort force cannot be negative")
        base = 0.836 * b * math.sqrt(b)
        return (base - float(to.offset)) / float(to.factor)

    base = float(value * from_.factor + from_.offset)
    if base < 0:
        raise Error("a negative speed cannot be converted to Beaufort")
    c = _cbrt(base / 0.836)
    return c * c


def _to_units(to):
    if isinstance(to, (list, tuple)):
        return [str(x) for x in to if str(x) != ""]
    s = ("" if to is None else str(to)).strip()
    return s.split("-and-") if "-and-" in s else ([s] if s else [])


def _mixed_from_error(from_unit):
    return ValueError(
        f"the mixed unit {from_unit!r} cannot be the source of a single "
        "value; convert each part")


def _mixed_to_error(to):
    return ValueError(
        f"the mixed unit {to!r} is a chain; use convert_unit_to_parts")

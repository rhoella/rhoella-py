"""CLDR transforms — transliteration by rule (rhoella/rhoella#445).

The engine evaluates the sealed CLDR 49 transform rules (rhoella-cldr
data/transforms.json: all 380 transforms with their verbatim tRule
text, metadata and the alias index) over the sealed Unicode property
tables (data/unicode-properties.json, UCD 18.0.0) — no ICU: the rules
and the properties are data. Ported from the Ruby reference
(reference/ruby/rhoella/transforms.rb), the arbiter. The predefined
normalization operations (NFC/NFD/NFKC/NFKD) evaluate the baked
UCD 18.0.0 tables (./normalization.py) on every path — never the host
unicodedata, whose Unicode version follows the Python runtime.

Public surfaces (rhoella/__init__.py): transforms (the transform
catalogue with a ``supported`` flag), transform_lookup(id) (alias
resolution through the baked alias index, including the backward
aliases and the CLDR script-name aliases) and transliterate(text, id).

== The rule notation (TR35 Part 2, Transform Rules Syntax; the ICU
   RuleBasedTransliterator semantics)

A transform's rule text is a list of ``;``-terminated statements:

  :: [set] ;            global filter: only characters in the set are
                        modified (contexts still see the rest of the
                        text); directional — ``:: ([set])`` is the
                        inverse filter
  :: Name ;             invoke another transform over the whole text
  $name = pattern ;     variable definition
  before { key } after → completed | revisit ;
                        a conversion rule: ``→`` forward only, ``←``
                        backward only (the inverse direction swaps the
                        halves), ``↔`` both (dual). ``{``/``}`` mark the
                        replaced span; ``|`` in the result places the
                        cursor; ``(...)`` captures with ``$1``..;
                        ``?`` ``*`` ``+`` are possessive quantifiers;
                        ``^`` anchors the match at the start of the
                        text; ``$`` at the end anchors at the end;
                        ``[$]`` (or a negated set) in a context matches
                        the start/end of the text (the noncharacter
                        U+FFFF, ICU's "aether"); ``&Name($1)`` applies a
                        transform to a capture.

Sets: ``[ ... ]`` (union by juxtaposition, ``&`` intersection, ``-``
difference, ranges, nested sets, leading ``^`` complement),
``[:name:]`` / ``\\p{...}`` / ``\\P{...}`` property sets resolved
against unicode-properties.json, ``\\uXXXX`` / ``\\UXXXXXXXX`` /
``\\x{...}`` / ``\\xHH`` escapes, ``$`` = U+FFFF, ``$var`` variable
references, and the ``{abc}`` string elements (a sequence matched as
one alternative, longest first beside the single code points).

The matcher follows ICU's semantics: rules are tried in order at the
current position; the before context is matched right to left, the key
and the after context left to right; a repetition is possessive; after
a replacement the cursor moves to the ``|`` mark (or the end of the
result), clamped to the matched context.

Compiled transforms live in the Context layer (./context.py, the
transforms store), so a source change (set_cldr_data) drops them with
the rest of the compiled CLDR state; the sealed artifacts are read
through the read-only Data layer (./data.py).
"""
from __future__ import annotations

import re
import unicodedata

from . import Error as _RhoellaError
from . import cldr as _cldr
from . import normalization as _normalization
from .cldr import CldrError
from .context import Context
from .unicode_set import UnicodeProperties, UnicodeSet


class Error(_RhoellaError):
    pass


class UnknownTransformError(Error):
    pass


class UnsupportedTransformError(Error):
    pass


# The virtual character at the boundaries of the text (ICU's "aether"):
# U+FFFF, a noncharacter that never appears in text.
ETHER = 0xFFFF
MAX_CP = 0x10FFFF

# The predefined transforms (Unicode operations; ICU's Any-* IDs).
PREDEFINED = {
    "nfc": "nfc", "nfd": "nfd", "nfkc": "nfkc", "nfkd": "nfkd",
    "lower": "lower", "upper": "upper", "title": "title",
    "null": "null", "remove": "remove",
    "fullwidth-halfwidth": "fullwidth_halfwidth",
    "halfwidth-fullwidth": "halfwidth_fullwidth",
}

PREDEF_NAMES = {
    "nfc": "NFC", "nfd": "NFD", "nfkc": "NFKC", "nfkd": "NFKD",
    "lower": "Lower", "upper": "Upper", "title": "Title", "null": "Null",
    "remove": "Remove",
    "fullwidth_halfwidth": "Fullwidth-Halfwidth",
    "halfwidth_fullwidth": "Halfwidth-Fullwidth",
}

# The special inverses (ICU's registered special inverse table).
SPECIAL_INVERSE = {
    "nfc": "nfd", "nfd": "nfc", "nfkc": "nfkd", "nfkd": "nfkc",
    "lower": "upper", "upper": "lower", "null": "null",
    "title": "lower",
    "fullwidth_halfwidth": "halfwidth_fullwidth",
    "halfwidth_fullwidth": "fullwidth_halfwidth",
}


def _ch(text, i):
    """The character at index i (None past the end) — the Ruby
    reference's chars[i]."""
    return text[i] if 0 <= i < len(text) else None


# --- character utilities ------------------------------------------------------

_WS_CHARS = " \t\n\r\f\v\u0085\u200e\u200f\u2028\u2029"


def _ws(c):
    return c is not None and c in _WS_CHARS


def _name_start(c):
    return c is not None and c.isalpha()


def _name_char(c):
    return c is not None and (c.isalpha() or c.isnumeric() or c == "_")


def _scan_name(text, i):
    """A transform-ID name at chars[i]: identifier characters with
    optional "-" / "/" separators (Hiragana-Katakana,
    Latin-Greek/UNGEGN)."""
    if not _name_start(_ch(text, i)):
        return None
    j = i + 1
    while _name_char(_ch(text, j)):
        j += 1
    while True:
        sep = _ch(text, j)
        if sep not in ("-", "/") or sep is None:
            break
        if not _name_char(_ch(text, j + 1)):
            break
        j += 2
        while _name_char(_ch(text, j)):
            j += 1
    return text[i:j]


# --- match-side AST -----------------------------------------------------------


class Lit:
    __slots__ = ("cps",)

    def __init__(self, cps):
        self.cps = tuple(cps)


class SetExpr:
    """A compiled UnicodeSet expression: the code-point ranges (a
    :class:`UnicodeSet`) plus the string elements (ICU's UnicodeSet
    string elements — ``{abc}`` in a rule set, a multi-code-point
    alternative). A CharSet matches one of the string elements (longest
    first) or one code point from the ranges."""

    __slots__ = ("ranges", "strings")

    def __init__(self, ranges, strings=()):
        self.ranges = ranges
        self.strings = tuple(
            sorted({tuple(x) for x in strings if x}, key=lambda x: -len(x)))

    @classmethod
    def of(cls, value):
        return cls(value, ())

    @classmethod
    def point(cls, cp):
        return cls(UnicodeSet([(cp, cp)]), ())

    @classmethod
    def empty(cls):
        return cls(UnicodeSet.empty(), ())

    def union(self, other):
        return SetExpr(self.ranges.union(other.ranges),
                       self.strings + other.strings)

    def intersect(self, other):
        o = set(other.strings)
        return SetExpr(self.ranges.intersect(other.ranges),
                       [x for x in self.strings if x in o])

    def difference(self, other):
        o = set(other.strings)
        return SetExpr(self.ranges.difference(other.ranges),
                       [x for x in self.strings if x not in o])

    def complement(self):
        return SetExpr(self.ranges.complement(), self.strings)

    def member(self, cp):
        return self.ranges.member(cp)

    # Match at pos, forward: the longest string element, else one
    # code point from the ranges. Returns the new position or None.
    def match_forward(self, cps, pos):
        n = len(cps)
        for st in self.strings:
            ln = len(st)
            if pos + ln <= n and tuple(cps[pos:pos + ln]) == st:
                return pos + ln
        if pos < n and self.ranges.member(cps[pos]):
            return pos + 1
        return None

    # Match before pos, backward (the string's last code point is at
    # pos - 1): the longest string element, else one code point.
    def match_backward(self, cps, pos):
        for st in self.strings:
            ln = len(st)
            if pos >= ln and tuple(cps[pos - ln:pos]) == st:
                return pos - ln
        if pos > 0 and self.ranges.member(cps[pos - 1]):
            return pos - 1
        return None


class CharSet:
    __slots__ = ("set",)

    def __init__(self, value):
        self.set = value


class Group:
    __slots__ = ("children", "cap")

    def __init__(self, children, cap):
        self.children = children
        self.cap = cap


class Seq:
    __slots__ = ("children",)

    def __init__(self, children):
        self.children = children


class Repeat:
    __slots__ = ("child", "min", "max")

    def __init__(self, child, minimum, maximum):
        self.child = child
        self.min = minimum
        self.max = maximum


class Ref:
    __slots__ = ("index",)

    def __init__(self, index):
        self.index = index


class Func:
    __slots__ = ("name", "args")

    def __init__(self, name, args):
        self.name = name
        self.args = args


class VarRef:
    __slots__ = ("name",)

    def __init__(self, name):
        self.name = name


class Half:
    __slots__ = ("elements", "ante", "post", "cursor", "cursor_offset",
                 "anchor_start", "anchor_end")

    def __init__(self, elements, ante, post, cursor, cursor_offset,
                 anchor_start, anchor_end):
        self.elements = elements
        self.ante = ante
        self.post = post
        self.cursor = cursor
        self.cursor_offset = cursor_offset
        self.anchor_start = anchor_start
        self.anchor_end = anchor_end


class Match:
    __slots__ = ("ante_start", "key_end", "post_end", "caps")

    def __init__(self, ante_start, key_end, post_end, caps):
        self.ante_start = ante_start
        self.key_end = key_end
        self.post_end = post_end
        self.caps = caps


class _Unsupported:
    __slots__ = ("reason",)

    def __init__(self, reason):
        self.reason = reason


# --- the compiled rule --------------------------------------------------------


class Rule:
    """The compiled form of a conversion rule: the before/key/after
    element lists and the result units ((kind, ...) tuples: "cp", cp;
    "ref", n; "func", name, units), the cursor position in buffer units,
    the cursor offset (``@``) and the anchors."""

    __slots__ = ("ante", "key", "post", "units", "cursor_units",
                 "cursor_offset", "anchor_start", "anchor_end")

    def __init__(self, ante, key, post, units, cursor_units, cursor_offset,
                 anchor_start, anchor_end):
        self.ante = ante
        self.key = key
        self.post = post
        self.units = units
        self.cursor_units = cursor_units
        self.cursor_offset = cursor_offset
        self.anchor_start = anchor_start
        self.anchor_end = anchor_end

    # Does the rule match at pos? Returns a Match or None.
    def match(self, cps, pos):
        caps = {}
        if not self.ante:
            ante_start = pos
        else:
            ante_start = _matcher_backward(self.ante, cps, pos, caps)
        if ante_start is None:
            return None
        if self.anchor_start and ante_start != 0:
            return None
        # The key sees the end-of-text aether too (ICU: a set containing
        # $ — or a negated set like $BOUNDARY = [^[:L:][:M:][:N:]] —
        # matches the text boundary in the key, zero-width). rhoella#470,
        # reference commit 17936c1.
        key_end = _matcher_forward(self.key, cps, pos, caps, ether=True)
        if key_end is None:
            return None
        post_end = key_end
        if self.post:
            post_end = _matcher_forward(self.post, cps, key_end, caps,
                                        ether=True)
            if post_end is None:
                return None
        if self.anchor_end and post_end != len(cps):
            return None
        return Match(ante_start, key_end, post_end, caps)

    # Replace the matched key at pos and return (new_pos, delta).
    def apply(self, cps, pos, m):
        key_start = pos
        key_end = m.key_end
        out, cursor_cp = self._build_result(cps, m)
        delta = len(out) - (key_end - key_start)
        cps[key_start:key_end] = out

        if self.cursor_offset == 0:
            new_start = key_start + (cursor_cp if cursor_cp is not None
                                     else len(out))
        else:
            new_start = self._cursor_with_offset(cps, key_start, out,
                                                 cursor_cp)

        limit = len(cps)
        upper = min(m.post_end + delta, limit)
        new_start = max(min(new_start, upper), m.ante_start)
        return new_start, delta

    # The expanded result: the code point array and the cursor position
    # in code points (None when no "|").
    def _build_result(self, cps, m):
        out = []
        cursor_cp = None
        for idx, unit in enumerate(self.units):
            if self.cursor_units is not None and idx == self.cursor_units:
                cursor_cp = len(out)
            kind = unit[0]
            if kind == "cp":
                out.append(unit[1])
            elif kind == "ref":
                span = m.caps.get(unit[1])
                if span is not None:
                    out.extend(cps[span[0]:span[1]])
            elif kind == "func":
                out.extend(apply_function(
                    unit[1], self._expand_units(cps, m, unit[2])))
        if self.cursor_units is not None and self.cursor_units >= len(self.units):
            cursor_cp = len(out)
        return out, cursor_cp

    @staticmethod
    def _expand_units(cps, m, units):
        out = []
        for unit in units:
            if unit[0] == "cp":
                out.append(unit[1])
            elif unit[0] == "ref":
                span = m.caps.get(unit[1])
                if span is not None:
                    out.extend(cps[span[0]:span[1]])
        return out

    # The "@" cursor offset: the cursor position is measured in buffer
    # units; a position before the output moves left of the key start,
    # a position after it moves right of the replacement.
    def _cursor_with_offset(self, cps, key_start, out, cursor_cp):
        units = len(self.units)
        base = self.cursor_units if self.cursor_units is not None else units
        pos = base + self.cursor_offset
        if pos < 0:
            p = key_start
            n = pos
            while n < 0 and p > 0:
                p -= 1
                n += 1
            return p + n
        if pos > units:
            p = key_start + len(out)
            n = pos - units
            while n > 0 and p < len(cps):
                p += 1
                n -= 1
            return p + n
        return key_start + (cursor_cp if cursor_cp is not None else len(out))


# --- the element matchers -----------------------------------------------------


def _match_lit(cps, pos, c):
    n = len(cps)
    m = len(c)
    if pos + m > n:
        return False
    for k in range(m):
        if cps[pos + k] != c[k]:
            return False
    return True


def _matcher_forward(elements, cps, pos, caps, ether=False):
    for el in elements:
        if isinstance(el, Lit):
            c = el.cps
            if not _match_lit(cps, pos, c):
                return None
            pos += len(c)
        elif isinstance(el, CharSet):
            if pos < len(cps):
                npos = el.set.match_forward(cps, pos)
                if npos is None:
                    return None
                pos = npos
            elif not (ether and el.set.member(ETHER)):
                return None
        elif isinstance(el, Seq):
            r = _matcher_forward(el.children, cps, pos, caps, ether=ether)
            if r is None:
                return None
            pos = r
        elif isinstance(el, Group):
            start = pos
            r = _matcher_forward(el.children, cps, pos, caps, ether=ether)
            if r is None:
                return None
            pos = r
            if el.cap is not None:
                caps[el.cap] = (start, pos)
        elif isinstance(el, Repeat):
            pos, ok = _repeat_forward(el, cps, pos, caps, ether)
            if not ok:
                return None
        else:
            raise UnsupportedTransformError(
                f"unexpected pattern element {type(el).__name__}")
    return pos


def _repeat_forward(rep, cps, pos, caps, ether):
    count = 0
    while True:
        if rep.max is not None and count >= rep.max:
            break
        snap = dict(caps)
        r = _matcher_forward((rep.child,), cps, pos, caps, ether=ether)
        if r is None:
            caps.clear()
            caps.update(snap)
            break
        count += 1
        if r == pos:
            break
        pos = r
    return pos, count >= rep.min


def _matcher_backward(elements, cps, pos, caps):
    i = len(elements) - 1
    while i >= 0:
        el = elements[i]
        if isinstance(el, Lit):
            c = el.cps
            ln = len(c)
            if pos < ln:
                return None
            for k in range(ln):
                if cps[pos - ln + k] != c[k]:
                    return None
            pos -= ln
        elif isinstance(el, CharSet):
            if pos > 0:
                npos = el.set.match_backward(cps, pos)
                if npos is None:
                    return None
                pos = npos
            elif not el.set.member(ETHER):
                return None
        elif isinstance(el, Seq):
            r = _matcher_backward(el.children, cps, pos, caps)
            if r is None:
                return None
            pos = r
        elif isinstance(el, Group):
            start = pos
            r = _matcher_backward(el.children, cps, pos, caps)
            if r is None:
                return None
            pos = r
            if el.cap is not None:
                caps[el.cap] = (pos, start)
        elif isinstance(el, Repeat):
            pos, ok = _repeat_backward(el, cps, pos, caps)
            if not ok:
                return None
        else:
            raise UnsupportedTransformError(
                f"unexpected pattern element {type(el).__name__}")
        i -= 1
    return pos


def _repeat_backward(rep, cps, pos, caps):
    count = 0
    while True:
        if rep.max is not None and count >= rep.max:
            break
        snap = dict(caps)
        r = _matcher_backward((rep.child,), cps, pos, caps)
        if r is None:
            caps.clear()
            caps.update(snap)
            break
        count += 1
        if r == pos:
            break
        pos = r
    return pos, count >= rep.min


# --- the steps -----------------------------------------------------------------


class GroupStep:
    """A group of conversion rules applied as one scan pass (ICU's
    TransliterationRuleSet::transliterate): at each position the first
    matching rule wins; after a replacement the cursor moves as the
    rule's cursor says and scanning continues."""

    __slots__ = ("rules",)

    def __init__(self, rules):
        self.rules = rules

    def apply(self, cps, start, limit):
        pos = start
        budget = 16 * (len(cps) + 1) + 1024
        while pos < limit and budget > 0:
            budget -= 1
            matched = False
            for rule in self.rules:
                m = rule.match(cps, pos)
                if m is None:
                    continue
                no_progress = (m.key_end == pos and m.post_end == pos
                               and not rule.ante and not rule.units)
                if no_progress:
                    continue
                new_pos, delta = rule.apply(cps, pos, m)
                limit += delta
                pos = new_pos
                matched = True
                break
            if not matched:
                pos += 1
        return limit


class InvokeStep:
    """A step that invokes another transform (a data transform or a
    predefined op) over the whole text, optionally filtered."""

    __slots__ = ("target", "op", "filter")

    def __init__(self, target=None, op=None, filter=None):
        self.target = target  # (transform_id, direction)
        self.op = op
        self.filter = filter

    def apply(self, cps, start, limit):
        if self.filter is not None:
            pos = start
            while True:
                while pos < limit and not self.filter.member(cps[pos]):
                    pos += 1
                run_start = pos
                while pos < limit and self.filter.member(cps[pos]):
                    pos += 1
                run_limit = pos
                if run_start == run_limit:
                    break
                new_limit = self._run(cps, run_start, run_limit)
                limit += new_limit - run_limit
                pos = new_limit
            return limit
        return self._run(cps, start, limit)

    def _run(self, cps, start, limit):
        if self.op is not None:
            return apply_predef(self.op, cps, start, limit)
        target = compiled_for(self.target[0], self.target[1])
        return apply_steps(target, cps, start, limit)


class Compiled:
    """The compiled form of one transform in one direction: the global
    filter and the ordered steps."""

    __slots__ = ("transform", "direction", "filter", "steps")

    def __init__(self, transform, direction, filter, steps):
        self.transform = transform
        self.direction = direction
        self.filter = filter
        self.steps = steps

    def apply_text(self, text):
        cps = [ord(ch) for ch in text]
        self.apply(cps)
        return "".join(chr(cp) for cp in cps)

    def apply(self, cps):
        if self.filter is not None:
            pos = 0
            while True:
                n = len(cps)
                while pos < n and not self.filter.member(cps[pos]):
                    pos += 1
                run_start = pos
                while pos < n and self.filter.member(cps[pos]):
                    pos += 1
                run_limit = pos
                if run_start == run_limit:
                    break
                pos = self.apply_steps(cps, run_start, run_limit)
        else:
            self.apply_steps(cps, 0, len(cps))
        return cps

    def apply_steps(self, cps, start, limit):
        for step in self.steps:
            limit = step.apply(cps, start, limit)
        return limit


def apply_steps(compiled, cps, start, limit):
    return compiled.apply_steps(cps, start, limit)


# --- UnicodeSet expressions in rule text --------------------------------------


class _SetReader:
    """Parses a UnicodeSet expression (``[ ... ]``) of a transform rule
    against the sealed unicode-properties artifact: ranges, nesting,
    ``^`` complement, ``&`` intersection, ``-`` difference, ``[:name:]``
    / ``\\p{...}`` / ``\\P{...}`` properties, ``\\uXXXX`` / ``\\xHH``
    escapes, ``$`` as the aether U+FFFF, ``$var`` variable sets and the
    ``{abc}`` string elements."""

    def __init__(self, text, pos, properties, var_set=None):
        self.text = text
        self.pos = pos
        self.props = properties
        self.var_set = var_set

    # Parse ``[ ... ]`` at pos; returns (UnicodeSet, end_pos).
    def parse_bracket(self):
        if _ch(self.text, self.pos) != "[":
            raise UnsupportedTransformError("expected [")
        if _ch(self.text, self.pos + 1) == ":":
            return self.parse_posix()

        self.pos += 1
        negate = False
        if _ch(self.text, self.pos) == "^":
            negate = True
            self.pos += 1
        value = self._parse_content("]")
        if _ch(self.text, self.pos) != "]":
            raise UnsupportedTransformError("unterminated UnicodeSet")
        self.pos += 1
        if negate:
            value = value.complement()
        return value, self.pos

    # Parse ``[:name:]`` at pos; returns (set, end_pos).
    def parse_posix(self):
        save = self.pos
        self.pos += 1
        if _ch(self.text, self.pos) != ":":
            raise UnsupportedTransformError("bad property set")
        self.pos += 1
        self._skip_ws()
        negate = False
        if _ch(self.text, self.pos) == "^":
            negate = True
            self.pos += 1
        name = []
        while True:
            c = _ch(self.text, self.pos)
            if c is None:
                break
            if c == ":" and _ch(self.text, self.pos + 1) == "]":
                self.pos += 2
                return SetExpr.of(
                    self.props.property("".join(name).strip(), negate)), self.pos
            name.append(c)
            self.pos += 1
        self.pos = save
        raise UnsupportedTransformError("unterminated property set")

    # Parse ``\p{...}`` / ``\P{...}`` at pos; returns (set, end_pos).
    def parse_property_escape(self):
        if not (_ch(self.text, self.pos) == "\\"
                and _ch(self.text, self.pos + 1) in ("p", "P")
                and _ch(self.text, self.pos + 2) == "{"):
            raise UnsupportedTransformError("bad property escape")
        negate = _ch(self.text, self.pos + 1) == "P"
        self.pos += 3
        name = []
        while True:
            c = _ch(self.text, self.pos)
            if c is None:
                break
            if c == "}":
                self.pos += 1
                return SetExpr.of(
                    self.props.property("".join(name).strip(), negate)), self.pos
            name.append(c)
            self.pos += 1
        raise UnsupportedTransformError("unterminated property escape")

    def _parse_content(self, stop):
        # Accumulate the plain union as raw ranges (a UnicodeSet
        # normalize per item would be quadratic on the big Han sets);
        # materialize a SetExpr only for the set operators. String
        # elements (``{abc}``) collect beside the ranges.
        ranges = []
        strings = []
        pending = None  # a single code point a following '-' may range with
        while True:
            self._skip_ws()
            c = _ch(self.text, self.pos)
            if c is None or c == stop:
                break
            if c == "&":
                self.pos += 1
                cur = SetExpr(UnicodeSet(ranges), strings).intersect(
                    self._parse_chunk(stop))
                ranges = list(cur.ranges.ranges)
                strings = list(cur.strings)
                pending = None
            elif c == "-":
                if pending is None and not ranges and not strings:
                    ranges.append((0x2D, 0x2D))
                    self.pos += 1
                    continue
                save = self.pos
                self.pos += 1
                self._skip_ws()
                if pending is not None and self._peek_single_char(stop):
                    c2 = self._read_char_item(stop)
                    if c2 is not None:
                        lo, hi = (pending, c2) if pending <= c2 else (c2, pending)
                        ranges.append((lo, hi))
                        pending = None
                        continue
                self.pos = save + 1
                self._skip_ws()
                if self.pos >= len(self.text) or _ch(self.text, self.pos) == stop:
                    ranges.append((0x2D, 0x2D))
                    continue
                cur = SetExpr(UnicodeSet(ranges), strings).difference(
                    self._parse_chunk(stop))
                ranges = list(cur.ranges.ranges)
                strings = list(cur.strings)
                pending = None
            else:
                item, single = self._parse_item(stop)
                ranges.extend(item.ranges.ranges)
                strings.extend(item.strings)
                pending = single
        return SetExpr(UnicodeSet(ranges), strings)

    def _parse_chunk(self, stop):
        self._skip_ws()
        if self.pos >= len(self.text) or _ch(self.text, self.pos) == stop:
            raise UnsupportedTransformError("missing set operand")
        item, _ = self._parse_item(stop)
        return item

    def _parse_item(self, stop):
        c = _ch(self.text, self.pos)
        if c == "[":
            item, _ = self.parse_bracket()
            return item, None
        if c == "\\":
            if _ch(self.text, self.pos + 1) in ("p", "P"):
                item, _ = self.parse_property_escape()
                return item, None
            cp = self._read_escape()
            return self._point_set(cp), cp
        if c == "$":
            if _name_start(_ch(self.text, self.pos + 1)):
                self.pos += 1
                start = self.pos
                while _name_char(_ch(self.text, self.pos)):
                    self.pos += 1
                name = self.text[start:self.pos]
                value = self.var_set(name) if self.var_set is not None else None
                if value is None:
                    raise UnsupportedTransformError(
                        f"undefined variable ${name} in a set")
                return value, None
            self.pos += 1
            return self._point_set(ETHER), ETHER
        if c == "{":
            return self._parse_string_element(), None
        if c == "]":
            raise UnsupportedTransformError("unexpected ] in UnicodeSet")
        cp = self._read_char_item(None)
        if cp is None:
            raise UnsupportedTransformError(
                f"unexpected {c!r} in UnicodeSet")
        return self._point_set(cp), cp

    def _parse_string_element(self):
        # A UnicodeSet string element at pos: ``{...}`` — a sequence of
        # code points matched as one alternative (ICU's string elements,
        # e.g. {ԵՎ} or {t͡ʃ}; escapes allowed).
        self.pos += 1
        cps = []
        while True:
            c = _ch(self.text, self.pos)
            if c is None:
                raise UnsupportedTransformError("unterminated string element")
            if c == "}":
                self.pos += 1
                break
            if c == "\\":
                cps.append(self._read_escape())
            else:
                cps.append(ord(c))
                self.pos += 1
        if not cps:
            raise UnsupportedTransformError("empty string element")
        return SetExpr(UnicodeSet.empty(), [tuple(cps)])

    def _peek_single_char(self, stop):
        c = _ch(self.text, self.pos)
        if c is None or c == stop or c in ("]", "&", "-", "[", "{"):
            return False
        if c == "\\" and _ch(self.text, self.pos + 1) in ("p", "P"):
            return False
        if c == "$" and _name_start(_ch(self.text, self.pos + 1)):
            return False
        return True

    def _read_char_item(self, stop):
        c = _ch(self.text, self.pos)
        if c is None:
            return None
        if c == "\\":
            if _ch(self.text, self.pos + 1) in ("p", "P"):
                return None
            return self._read_escape()
        if c == "$" and not _name_start(_ch(self.text, self.pos + 1)):
            self.pos += 1
            return ETHER
        self.pos += 1
        return ord(c)

    def _read_escape(self):
        # pos at '\'
        c = _ch(self.text, self.pos + 1)
        if c is None:
            raise UnsupportedTransformError("trailing backslash")
        if c == "u":
            hex_digits = self.text[self.pos + 2:self.pos + 6]
            if not re.fullmatch(r"[0-9A-Fa-f]{4}", hex_digits):
                raise UnsupportedTransformError("bad \\u escape")
            self.pos += 6
            return int(hex_digits, 16)
        if c == "U":
            hex_digits = self.text[self.pos + 2:self.pos + 10]
            if not re.fullmatch(r"[0-9A-Fa-f]{8}", hex_digits):
                raise UnsupportedTransformError("bad \\U escape")
            self.pos += 10
            return int(hex_digits, 16)
        if c == "x":
            if _ch(self.text, self.pos + 2) == "{":
                j = self.pos + 3
                hex_digits = []
                while True:
                    ch = _ch(self.text, j)
                    if ch is None or ch == "}":
                        break
                    hex_digits.append(ch)
                    j += 1
                digits = "".join(hex_digits)
                if not (_ch(self.text, j) == "}"
                        and re.fullmatch(r"[0-9A-Fa-f]{1,6}", digits)):
                    raise UnsupportedTransformError("bad \\x escape")
                self.pos = j + 1
                return int(digits, 16)
            hex_digits = self.text[self.pos + 2:self.pos + 4]
            if not re.fullmatch(r"[0-9A-Fa-f]{2}", hex_digits):
                raise UnsupportedTransformError("bad \\x escape")
            self.pos += 4
            return int(hex_digits, 16)
        if c == "c":
            ch = _ch(self.text, self.pos + 2)
            if ch is None:
                raise UnsupportedTransformError("bad \\c escape")
            self.pos += 3
            return ord(ch.upper()) - 64
        if c == "t":
            self.pos += 2
            return 0x09
        if c == "n":
            self.pos += 2
            return 0x0A
        if c == "r":
            self.pos += 2
            return 0x0D
        self.pos += 2
        return ord(c)

    def _skip_ws(self):
        while _ws(_ch(self.text, self.pos)):
            self.pos += 1

    @staticmethod
    def _point_set(cp):
        return SetExpr.point(cp)


# --- pattern half parser ------------------------------------------------------


def _read_quoted(text, i):
    # text[i] == "'"
    if _ch(text, i + 1) == "'":
        return "'", i + 2
    out = []
    j = i + 1
    n = len(text)
    while True:
        k = j
        while k < n and text[k] != "'":
            k += 1
        if k >= n:
            raise UnsupportedTransformError("unterminated quote")
        out.append(text[j:k])
        if _ch(text, k + 1) == "'":
            out.append("'")
            j = k + 2
        else:
            return "".join(out), k + 1


def _read_escape(text, i):
    c = _ch(text, i + 1)
    if c is None:
        raise UnsupportedTransformError("trailing backslash")
    if c == "u":
        hex_digits = text[i + 2:i + 6]
        if not re.fullmatch(r"[0-9A-Fa-f]{4}", hex_digits):
            raise UnsupportedTransformError("bad \\u escape")
        return int(hex_digits, 16), i + 6
    if c == "U":
        hex_digits = text[i + 2:i + 10]
        if not re.fullmatch(r"[0-9A-Fa-f]{8}", hex_digits):
            raise UnsupportedTransformError("bad \\U escape")
        return int(hex_digits, 16), i + 10
    if c == "x":
        if _ch(text, i + 2) == "{":
            j = i + 3
            hex_digits = []
            while True:
                ch = _ch(text, j)
                if ch is None or ch == "}":
                    break
                hex_digits.append(ch)
                j += 1
            digits = "".join(hex_digits)
            if not (_ch(text, j) == "}"
                    and re.fullmatch(r"[0-9A-Fa-f]{1,6}", digits)):
                raise UnsupportedTransformError("bad \\x escape")
            return int(digits, 16), j + 1
        hex_digits = text[i + 2:i + 4]
        if not re.fullmatch(r"[0-9A-Fa-f]{2}", hex_digits):
            raise UnsupportedTransformError("bad \\x escape")
        return int(hex_digits, 16), i + 4
    if c == "c":
        ch = _ch(text, i + 2)
        if ch is None:
            raise UnsupportedTransformError("bad \\c escape")
        return ord(ch.upper()) - 64, i + 3
    if c == "t":
        return 0x09, i + 2
    if c == "n":
        return 0x0A, i + 2
    if c == "r":
        return 0x0D, i + 2
    return ord(c), i + 2


class _HalfReader:
    """Parses one side of a conversion rule (or a variable definition's
    right side) into the element list plus the ``{``/``}`` context
    marks, the ``|`` cursor, the ``@`` cursor offset and the anchors."""

    def __init__(self, properties, variables, capture_counter):
        self.props = properties
        self.variables = variables
        self.capture_counter = capture_counter
        self.defining = None
        self._dot_set_cache = None

    def parse(self, text):
        elements = []
        ante = None
        post = None
        cursor = None
        cursor_offset = 0
        cursor_offset_pos = None
        anchor_start = False
        anchor_end = False
        i = 0
        n = len(text)
        while i < n:
            ch = text[i]
            if _ws(ch):
                i += 1
                continue
            if ch == "\\":
                if _ch(text, i + 1) in ("p", "P"):
                    value, i = _SetReader(
                        text, i, self.props,
                        self._var_set_proc()).parse_property_escape()
                    elements.append(CharSet(value))
                else:
                    cp, i = _read_escape(text, i)
                    elements.append(Lit((cp,)))
            elif ch == "'":
                value, i = _read_quoted(text, i)
                if value:
                    elements.append(Lit(tuple(ord(x) for x in value)))
            elif ch == "[":
                value, i = _SetReader(
                    text, i, self.props, self._var_set_proc()).parse_bracket()
                elements.append(CharSet(value))
            elif ch == "(":
                self.capture_counter[0] += 1
                cap = self.capture_counter[0]
                close = self._matching_paren(text, i + 1)
                if close is None:
                    raise UnsupportedTransformError("unclosed ( in rule")
                inner = self.parse(text[i + 1:close])
                if (inner.ante is not None or inner.post is not None
                        or inner.cursor is not None or inner.anchor_start
                        or inner.anchor_end or inner.cursor_offset != 0):
                    raise UnsupportedTransformError(
                        "context markers inside a group")
                elements.append(Group(inner.elements, cap))
                i = close + 1
            elif ch == ")":
                raise UnsupportedTransformError("unmatched ) in rule")
            elif ch == "$":
                nxt = _ch(text, i + 1)
                if nxt is not None and nxt in "123456789":
                    j = i + 1
                    while True:
                        c = _ch(text, j)
                        if c is None or c not in "0123456789":
                            break
                        j += 1
                    elements.append(Ref(int(text[i + 1:j])))
                    i = j
                elif _name_start(nxt):
                    j = i + 2
                    while _name_char(_ch(text, j)):
                        j += 1
                    name = text[i + 1:j]
                    if name in self.variables:
                        elements.append(Seq(self.variables[name]))
                    elif (self.defining is not None and self.defining == name
                          and not _defined_placeholder(elements)):
                        elements.append(VarRef(name))
                    else:
                        raise UnsupportedTransformError(
                            f"undefined variable ${name}")
                    i = j
                else:
                    anchor_end = True
                    i += 1
            elif ch == "&":
                fn, i = self._read_function(text, i)
                elements.append(fn)
            elif ch == ".":
                elements.append(CharSet(self._dot_set()))
                i += 1
            elif ch in "*+?":
                if not elements:
                    raise UnsupportedTransformError("misplaced quantifier")
                atom = elements.pop()
                minimum, maximum = {"*": (0, None), "+": (1, None),
                                    "?": (0, 1)}[ch]
                elements.append(Repeat(atom, minimum, maximum))
                i += 1
            elif ch == "{":
                if ante is not None:
                    raise UnsupportedTransformError("multiple before contexts")
                ante = len(elements)
                i += 1
            elif ch == "}":
                post = len(elements)
                i += 1
            elif ch == "|":
                cursor = len(elements)
                i += 1
            elif ch == "@":
                if cursor_offset < 0:
                    if elements:
                        raise UnsupportedTransformError("misplaced @")
                    cursor_offset -= 1
                elif cursor_offset > 0:
                    if not (len(elements) == cursor_offset_pos
                            and cursor is None):
                        raise UnsupportedTransformError("misplaced @")
                    cursor_offset += 1
                elif cursor == 0 and not elements:
                    cursor_offset = -1
                elif cursor is None:
                    cursor_offset_pos = len(elements)
                    cursor_offset = 1
                else:
                    raise UnsupportedTransformError("misplaced @")
                i += 1
            elif ch == "^":
                if elements or anchor_start:
                    raise UnsupportedTransformError("misplaced ^")
                anchor_start = True
                i += 1
            else:
                elements.append(Lit((ord(ch),)))
                i += 1
        return Half(elements, ante, post, cursor, cursor_offset,
                    anchor_start, anchor_end)

    def _var_set_proc(self):
        if not self.variables:
            return None

        def resolve(name):
            elements = self.variables.get(name)
            if elements is None:
                return None
            return self._char_set_of(elements)

        return resolve

    def _char_set_of(self, elements):
        acc = SetExpr.empty()
        for el in elements:
            if isinstance(el, Lit):
                if len(el.cps) == 1:
                    acc = acc.union(SetExpr.point(el.cps[0]))
                else:
                    raise UnsupportedTransformError(
                        "a multi-character variable cannot be used inside a set")
            elif isinstance(el, CharSet):
                acc = acc.union(el.set)
            elif isinstance(el, (Seq, Group)):
                acc = acc.union(self._char_set_of(el.children))
            elif isinstance(el, Repeat):
                acc = acc.union(self._char_set_of([el.child]))
            else:
                raise UnsupportedTransformError(
                    "a variable of this shape cannot be used inside a set")
        return acc

    def _dot_set(self):
        if self._dot_set_cache is None:
            reader = _SetReader("[^[:Zp:][:Zl:]\\r\\n$]", 0, self.props, None)
            value, _ = reader.parse_bracket()
            self._dot_set_cache = value
        return self._dot_set_cache

    def _matching_paren(self, text, start):
        depth = 1
        i = start
        n = len(text)
        while i < n:
            c = text[i]
            if c == "\\":
                i += 2
                continue
            if c == "'":
                _, i = _read_quoted(text, i)
                continue
            if c == "[":
                # A set in the scan may reference a variable: resolve it
                # with the half's variable table so the bracket balances.
                _, i = _SetReader(text, i, self.props,
                                  self._var_set_proc()).parse_bracket()
                continue
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    return i
            i += 1
        return None

    # &Name(args): a transform applied to the captured text.
    def _read_function(self, text, i):
        j = i + 1
        while _ws(_ch(text, j)):
            j += 1
        name = _scan_name(text, j)
        if name is None:
            raise UnsupportedTransformError("malformed function call")
        j += len(name)
        while _ws(_ch(text, j)):
            j += 1
        if _ch(text, j) != "(":
            raise UnsupportedTransformError(f"function call without ( : {name}")
        close = self._matching_paren(text, j + 1)
        if close is None:
            raise UnsupportedTransformError("unclosed function call")
        args = self.parse(text[j + 1:close])
        if (args.ante is not None or args.post is not None
                or args.cursor is not None or args.anchor_start
                or args.anchor_end or args.cursor_offset != 0):
            raise UnsupportedTransformError(
                "context markers inside a function call")
        return Func(name, args.elements), close + 1


def _defined_placeholder(elements):
    return any(isinstance(el, VarRef) for el in elements)


def _collect_refs(el):
    if isinstance(el, Lit) or isinstance(el, CharSet):
        return []
    if isinstance(el, (Seq, Group)):
        out = []
        for child in el.children:
            out.extend(_collect_refs(child))
        return out
    if isinstance(el, Repeat):
        return _collect_refs(el.child)
    if isinstance(el, Ref):
        return [el.index]
    return []


def _collect_unit_refs(units):
    out = []
    for unit in units:
        if unit[0] == "ref":
            out.append(unit[1])
        elif unit[0] == "func":
            out.extend(_collect_unit_refs(unit[2]))
    return out


_NOT_SINGLE = object()


class _RuleCompiler:
    """Compiles one transform's rule text for one direction into the
    steps and the global filter (ICU's TransliteratorParser for a
    RuleBasedTransliterator, without the stand-in indirection)."""

    def __init__(self, artifact, properties, direction, stack):
        self.props = properties
        self.direction = "forward" if str(direction) == "forward" else "reverse"
        self.stack = stack
        self.variables = {}
        self.steps = []
        self.rules = []
        self.filter = None
        self.capture_counter = [0]
        self.half = _HalfReader(properties, self.variables,
                                self.capture_counter)
        self.artifact = artifact

    def compile(self, rule_text):
        for stmt in self._each_statement(rule_text):
            try:
                if stmt.startswith("::"):
                    self._flush()
                    self._handle_id_rule(stmt[2:].strip())
                else:
                    found = self._find_operator(stmt)
                    if found is None:
                        raise UnsupportedTransformError("rule without an operator")
                    op_pos, op_len, kind = found
                    if kind == "define":
                        self._handle_variable_def(stmt, op_pos, op_len)
                    else:
                        self._handle_conversion(stmt, op_pos, op_len, kind)
            except UnsupportedTransformError as error:
                raise UnsupportedTransformError(
                    f"{error} (rule: {stmt[:90]!r})") from None
        self._flush()
        if self.direction == "reverse":
            self.steps.reverse()
        return self

    @staticmethod
    def _find_operator(s):
        """The top-level operator of a rule statement: ``=``,
        ``→``/``←``/``↔``, the ASCII forms ``>``, ``<``, ``<>``, at
        depth 0 outside quotes, sets and escapes. Returns (index, length,
        kind) or None."""
        i = 0
        n = len(s)
        depth = 0
        quote = None
        while i < n:
            c = s[i]
            if c == "\\":
                i += 2
                continue
            if quote:
                if c == quote:
                    quote = None
                i += 1
                continue
            if c == "'":
                if depth == 0:
                    quote = c
                i += 1
            elif c == "[":
                depth += 1
                i += 1
            elif c == "]":
                depth = max(depth - 1, 0)
                i += 1
            elif c in ("=", ">", "<", "→", "←", "↔"):
                if depth == 0:
                    if c == "<" and _ch(s, i + 1) == ">":
                        return i, 2, "both"
                    kind = {"=": "define", ">": "forward", "→": "forward",
                            "<": "backward", "←": "backward",
                            "↔": "both"}[c]
                    return i, 1, kind
                i += 1
            else:
                i += 1
        return None

    def _flush(self):
        if not self.rules:
            return
        self.steps.append(GroupStep(self.rules))
        self.rules = []

    @staticmethod
    def _each_statement(text):
        """``;``-terminated statements; ``#`` starts a comment to the end
        of the line outside quotes and sets."""
        buf = []
        i = 0
        n = len(text)
        depth = 0
        quote = None
        while i < n:
            c = text[i]
            # Inside a quoted literal nothing is an escape (a quote is
            # closed only by the next quote, and ``''`` toggles closed
            # and open again) — so a backslash there is an ordinary
            # character ('\\' is the one-character string "\\").
            if quote:
                buf.append(c)
                if c == quote:
                    quote = None
                i += 1
                continue
            if c == "\\" and i + 1 < n:
                buf.append(c)
                buf.append(text[i + 1])
                i += 2
                continue
            if c == "'" and depth == 0:
                quote = c
                buf.append(c)
                i += 1
                continue
            if c == "#" and depth == 0:
                while i < n and text[i] != "\n":
                    i += 1
                continue
            if c == "[":
                depth += 1
            elif c == "]":
                depth = max(depth - 1, 0)
            if c == ";" and depth == 0:
                stmt = "".join(buf).strip()
                if stmt:
                    yield stmt
                buf = []
                i += 1
                continue
            buf.append(c)
            i += 1
        stmt = "".join(buf).strip()
        if stmt:
            yield stmt

    def _handle_variable_def(self, stmt, op_pos, op_len):
        lhs = stmt[:op_pos].strip()
        rhs = stmt[op_pos + op_len:].strip()
        if not lhs.startswith("$"):
            raise UnsupportedTransformError(
                f"malformed variable definition {lhs!r}")
        name = lhs[1:]
        if (not name or not _name_start(name[0])
                or not all(_name_char(c) for c in name[1:])):
            raise UnsupportedTransformError(
                f"malformed variable definition {lhs!r}")

        self.half.defining = name
        self.capture_counter[0] = 0
        value = self.half.parse(rhs)
        self.half.defining = None
        if (value.ante is not None or value.post is not None
                or value.cursor is not None or value.anchor_start
                or value.anchor_end or value.cursor_offset != 0):
            raise UnsupportedTransformError(
                f"context markers in the definition of ${name}")

        self.variables[name] = value.elements

    def _handle_conversion(self, stmt, op_pos, op_len, kind):
        active = (kind in ("forward", "both") if self.direction == "forward"
                  else kind in ("backward", "both"))
        if not active:
            return

        lhs_text = stmt[:op_pos]
        rhs_text = stmt[op_pos + op_len:]

        self.capture_counter[0] = 0
        self.half.defining = None
        lhs = self.half.parse(lhs_text)
        rhs = self.half.parse(rhs_text)

        if self.direction == "reverse":
            lhs, rhs = rhs, lhs

        if kind == "both":
            rhs = self._strip_context(rhs)
            lhs = self._clear_cursor(lhs)

        if (rhs.ante is not None or rhs.post is not None
                or rhs.anchor_start or rhs.anchor_end):
            raise UnsupportedTransformError("context or anchor on the result side")
        if lhs.cursor is not None:
            raise UnsupportedTransformError("cursor on the input side")

        a = lhs.ante if lhs.ante is not None else 0
        b = lhs.post if lhs.post is not None else len(lhs.elements)
        if b < a:
            raise UnsupportedTransformError("misplaced context braces")

        ante = lhs.elements[:a]
        key = lhs.elements[a:b]
        post = lhs.elements[b:]

        ra = rhs.ante if rhs.ante is not None else 0
        rb = rhs.post if rhs.post is not None else len(rhs.elements)
        res_elements = rhs.elements[ra:rb]
        cursor_index = (max(rhs.cursor - ra, 0)
                        if rhs.cursor is not None else None)
        if cursor_index is not None and cursor_index > len(res_elements):
            raise UnsupportedTransformError("cursor outside the result text")

        units = self._flatten_output(res_elements)
        cursor_units = (len(self._flatten_output(res_elements[:cursor_index]))
                        if cursor_index is not None else None)
        self._validate_refs(ante, key, post, units)

        self.rules.append(Rule(ante, key, post, units, cursor_units,
                               rhs.cursor_offset, lhs.anchor_start,
                               lhs.anchor_end))

    @staticmethod
    def _strip_context(half):
        a = half.ante if half.ante is not None else 0
        b = half.post if half.post is not None else len(half.elements)
        elems = half.elements[a:b]
        cursor = (half.cursor - a) if half.cursor is not None else None
        return Half(elems, None, None, cursor, half.cursor_offset,
                    False, False)

    @staticmethod
    def _clear_cursor(half):
        return Half(half.elements, half.ante, half.post, None, 0,
                    half.anchor_start, half.anchor_end)

    def _flatten_output(self, elements):
        units = []
        for el in elements:
            if isinstance(el, Lit):
                for cp in el.cps:
                    units.append(("cp", cp))
            elif isinstance(el, Seq):
                units.extend(self._flatten_output(el.children))
            elif isinstance(el, Ref):
                units.append(("ref", el.index))
            elif isinstance(el, Func):
                units.append(("func", el.name,
                              tuple(self._flatten_output(el.args))))
            elif isinstance(el, VarRef):
                raise UnsupportedTransformError(
                    "a variable cannot be defined recursively")
            else:
                raise UnsupportedTransformError(
                    f"a {type(el).__name__} element is not allowed in a result")
        return units

    def _validate_refs(self, ante, key, post, units):
        refs = []
        for el in list(ante) + list(key) + list(post):
            refs.extend(_collect_refs(el))
        refs.extend(_collect_unit_refs(units))
        maximum = self.capture_counter[0]
        for n in refs:
            if n < 1 or n > maximum:
                raise UnsupportedTransformError(
                    f"segment reference ${n} has no capture")

    # A "::" statement: a transform invocation or a global filter.
    def _handle_id_rule(self, text):
        spec = self._parse_single_id(text)
        if spec is not _NOT_SINGLE:
            if spec is None:
                return
            self.steps.append(step_for(spec["name"], spec["filter"],
                                       inverse=spec["inverse"],
                                       stack=self.stack))
            return

        gf = self._parse_global_filter(text)
        if gf is None:
            raise UnsupportedTransformError(
                f"unparseable transform rule :: {text!r}")

        value, with_parens = gf
        applies = (self.direction == "forward") == (with_parens == 0)
        if not applies:
            return
        if self.filter is not None:
            raise UnsupportedTransformError("multiple global filters")

        self.filter = value

    def _parse_global_filter(self, text):
        i = 0
        while _ws(_ch(text, i)):
            i += 1
        with_parens = 0
        if _ch(text, i) == "(":
            with_parens = 1
            i += 1
            while _ws(_ch(text, i)):
                i += 1
        if _ch(text, i) != "[":
            return None
        value, pos = _SetReader(text, i, self.props, None).parse_bracket()
        rest = text[pos:].strip()
        if with_parens == 1:
            if rest != ")":
                return None
            rest = ""
        if rest != "":
            return None
        return value, with_parens

    # Parse the ID part of a "::" rule into {name, filter, inverse},
    # None (no active part in this direction), or _NOT_SINGLE.
    def _parse_single_id(self, text):
        i = 0
        n = len(text)

        def skip():
            nonlocal i
            while _ws(_ch(text, i)):
                i += 1

        skip()
        f0 = None
        if _ch(text, i) == "[":
            f0, i = _SetReader(text, i, self.props, None).parse_bracket()
            skip()
        saw_paren = False
        specs_a = None
        specs_b = None
        if _ch(text, i) == "(":
            saw_paren = True
            i += 1
            skip()
            f1 = None
            if _ch(text, i) == "[":
                f1, i = _SetReader(text, i, self.props, None).parse_bracket()
                skip()
            name1 = _scan_name(text, i)
            if name1:
                i += len(name1)
            skip()
            if _ch(text, i) != ")":
                return _NOT_SINGLE
            i += 1
            if name1 is None:
                # ":: ([set])" is the inverse global filter; ":: [set] ()"
                # is invalid
                if f1 is not None or f0 is not None:
                    return _NOT_SINGLE
                specs_b = None  # ":: ()" — the null transform
            else:
                specs_b = {"name": name1, "filter": f1}
        else:
            name0 = _scan_name(text, i)
            if name0 is None:
                return _NOT_SINGLE
            i += len(name0)
            specs_a = {"name": name0, "filter": f0}
            skip()
            if _ch(text, i) == "(":
                saw_paren = True
                i += 1
                skip()
                f1 = None
                if _ch(text, i) == "[":
                    f1, i = _SetReader(text, i, self.props, None).parse_bracket()
                    skip()
                name1 = _scan_name(text, i)
                if name1:
                    i += len(name1)
                skip()
                if _ch(text, i) != ")":
                    return _NOT_SINGLE
                i += 1
                specs_b = ({"name": name1, "filter": f1}
                           if name1 is not None else None)
        skip()
        if i < n:
            raise UnsupportedTransformError(
                f"trailing text in transform rule :: {text!r}")

        if self.direction == "forward":
            if specs_a is not None:
                return {"name": specs_a["name"], "filter": specs_a["filter"],
                        "inverse": False}
            return None
        if saw_paren:
            if specs_b is not None:
                return {"name": specs_b["name"], "filter": specs_b["filter"],
                        "inverse": False}
            return None
        return {"name": specs_a["name"], "filter": specs_a["filter"],
                "inverse": True}


# --- the fullwidth/halfwidth builtin maps -------------------------------------


def _build_halfwidth_to_fullwidth():
    """Halfwidth-Fullwidth: the Unicode Halfwidth and Fullwidth Forms
    compatibility expansions (ASCII printable → fullwidth forms, the
    halfwidth katakana/punctuation/hangul block and the halfwidth
    symbols → their fullwidth forms)."""
    table = {0x20: (0x3000,)}
    for c in range(0x21, 0x7F):
        table[c] = (c + 0xFEE0,)
    for c in range(0xFF61, 0xFFDD):
        table[c] = tuple(ord(x) for x in unicodedata.normalize("NFKC", chr(c)))
    for c in range(0xFFE8, 0xFFEF):
        table[c] = tuple(ord(x) for x in unicodedata.normalize("NFKC", chr(c)))
    for k, v in {0xA2: 0xFFE0, 0xA3: 0xFFE1, 0xA5: 0xFFE5, 0xA6: 0xFFE4,
                 0xAC: 0xFFE2, 0xAF: 0xFFE3, 0x20A9: 0xFFE6}.items():
        table[k] = (v,)
    return table


HALFWIDTH_TO_FULLWIDTH = _build_halfwidth_to_fullwidth()


def _build_fullwidth_to_halfwidth():
    """Fullwidth-Halfwidth: the inverse map (fullwidth forms → halfwidth
    forms), with the voiced/semi-voiced katakana decomposing to base +
    halfwidth mark (ガ → ｶﾞ)."""
    rev = {}
    for hw, full in HALFWIDTH_TO_FULLWIDTH.items():
        if len(full) == 1 and full[0] not in rev:
            rev[full[0]] = hw
    return rev


FULLWIDTH_TO_HALFWIDTH = _build_fullwidth_to_halfwidth()


# --- the engine ---------------------------------------------------------------


def _memo(store, key, compute):
    if key not in store:
        store[key] = compute()
    return store[key]


def _record_index():
    def build():
        return {rec["id"]: rec for rec in _cldr.transforms()["transforms"]}

    return _memo(Context.transforms, "records", build)


def _unicode_properties():
    return _memo(Context.transforms, "properties",
                 lambda: UnicodeProperties(_cldr.unicode_properties()))


def _ci_aliases():
    def build():
        out = {}
        for key, value in _cldr.transforms()["aliases"].items():
            out.setdefault(key.lower(), value)
        return out

    return _memo(Context.transforms, "ci_aliases", build)


def _predef_op(name):
    n = "" if name is None else str(name).lower()
    if n in PREDEFINED:
        return PREDEFINED[n]
    if n.startswith("any-"):
        rest = n[4:]
        if rest in PREDEFINED:
            return PREDEFINED[rest]
    return None


def _normalize_script_id(key):
    base, sep, variant = key.partition("/")
    parts = base.split("-")
    if not (1 <= len(parts) <= 2):
        return None
    if not all(re.fullmatch(r"[A-Za-z]+", p) for p in parts):
        return None
    aliases = (_cldr.unicode_properties().get("value_aliases") or {}).get(
        "Script") or {}
    norm = [aliases.get(p, p) for p in parts]
    if norm == parts:
        return None
    out = "-".join(norm)
    if sep:
        out += "/" + variant
    return out


def _alias_lookup(key):
    al = _cldr.transforms()["aliases"]
    entry = al.get(key)
    if entry is not None:
        return entry
    norm = _normalize_script_id(key)
    if norm is not None:
        entry = al.get(norm)
        if entry is not None:
            return entry
    ci = _ci_aliases()
    entry = ci.get(key.lower())
    if entry is not None:
        return entry
    if norm is not None:
        return ci.get(norm.lower())
    return None


def _swap_id(name):
    base, sep, variant = name.partition("/")
    parts = base.split("-")
    if len(parts) != 2:
        return None
    swapped = f"{parts[1]}-{parts[0]}"
    if sep:
        swapped += "/" + variant
    return swapped


def _compile_uncached(transform_id, direction, stack):
    record = _record_index().get(transform_id)
    if record is None:
        return _Unsupported(f"no transform {transform_id!r}")
    try:
        compiler = _RuleCompiler(_cldr.transforms(), _unicode_properties(),
                                 direction, stack)
        compiler.compile(record["rule"])
        return Compiled(transform_id, direction, compiler.filter,
                        compiler.steps)
    except UnsupportedTransformError as error:
        return _Unsupported(str(error))


def compiled_for(transform_id, direction, stack=None):
    """The compiled transform for (id, direction), cached per Context
    (clears with the rest of the compiled CLDR state on reset /
    set_cldr_data). Raises UnsupportedTransformError for an unsupported
    transform."""
    if stack is None:
        stack = []
    key = (transform_id, direction)
    if key in stack:
        raise UnsupportedTransformError(
            f"circular transform chain through {transform_id}")

    memo = Context.transforms.setdefault("compiled", {})
    if key not in memo:
        memo[key] = _compile_uncached(transform_id, direction,
                                      list(stack) + [key])
    entry = memo[key]
    if isinstance(entry, _Unsupported):
        raise UnsupportedTransformError(entry.reason)
    return entry


def _supported(transform_id, direction):
    try:
        compiled_for(transform_id, direction)
        return True
    except UnsupportedTransformError:
        return False


def _step_for(name, filter, inverse, stack):
    """Resolve a name appearing in a "::" rule (or a "&Name(...)"
    function) to a step. ``inverse`` asks for the inverse ID (the
    special inverses for the predefined transforms, the swapped
    source-target for a data transform)."""
    if inverse:
        op = _predef_op(name)
        if op is not None:
            inv = SPECIAL_INVERSE.get(op)
            if inv is None:
                raise UnsupportedTransformError(
                    f"no inverse for {PREDEF_NAMES[op]}")
            return InvokeStep(op=inv, filter=filter)
        swapped = _swap_id(name)
        if swapped is None:
            raise UnsupportedTransformError(f"no inverse for {name}")
        entry = _alias_lookup(swapped)
        if entry is None:
            raise UnsupportedTransformError(
                f"the inverse of {name} ({swapped}) is not in the package")
        return _validated_step(entry, filter, stack)

    op = _predef_op(name)
    if op is not None:
        return InvokeStep(op=op, filter=filter)

    entry = _alias_lookup(name)
    if entry is None:
        raise UnsupportedTransformError(
            f"references {name}, which is not in the package")
    return _validated_step(entry, filter, stack)


def step_for(name, filter, inverse, stack):
    return _step_for(name, filter, inverse=inverse, stack=stack)


def _validated_step(entry, filter, stack):
    # force compilation now so an unsupported dependency marks this
    # transform unsupported too
    compiled_for(entry["transform"], entry["direction"], stack)
    return InvokeStep(target=(entry["transform"], entry["direction"]),
                      filter=filter)


def apply_function(name, cps):
    op = _predef_op(name)
    if op is not None:
        out = list(cps)
        apply_predef(op, out, 0, len(out))
        return out
    entry = _alias_lookup(name)
    if entry is None:
        raise UnsupportedTransformError(
            f"function transform {name!r} is not in the package")
    compiled = compiled_for(entry["transform"], entry["direction"])
    out = list(cps)
    compiled.apply(out)
    return out


def _kana_compose_map():
    """The kana + voiced mark compositions (ｶﾞ → ガ) from the baked
    canonical decomposition table (the reference's kana_compose_map)."""
    def build():
        table = {}
        for cp, d in _normalization.nfd_entries():
            if len(d) == 2 and d[1] in (0x3099, 0x309A):
                table[(d[0], d[1])] = cp
        return table

    return _memo(Context.transforms, "kana_compose", build)


def _nfd_of(cp):
    """The full canonical decomposition of cp from the baked UCD 18.0.0
    table (normalization.nfd_of), or None when cp is already in NFD."""
    return _normalization.nfd_of(cp)


def _halfwidth_to_fullwidth(sl):
    out = []
    compose = _kana_compose_map()
    for cp in sl:
        mapped = HALFWIDTH_TO_FULLWIDTH.get(cp, (cp,))
        for m in mapped:
            if m in (0x3099, 0x309A) and out:
                comp = compose.get((out[-1], m))
                if comp is not None:
                    out[-1] = comp
                    continue
            out.append(m)
    return out


def _fullwidth_to_halfwidth(sl):
    out = []
    for cp in sl:
        r = FULLWIDTH_TO_HALFWIDTH.get(cp)
        if r is not None:
            out.append(r)
        elif 0x30A1 <= cp <= 0x30FA:
            d = _nfd_of(cp)
            if (d is not None and len(d) > 1
                    and all(x in FULLWIDTH_TO_HALFWIDTH for x in d)):
                out.extend(FULLWIDTH_TO_HALFWIDTH[x] for x in d)
            else:
                out.append(cp)
        else:
            out.append(cp)
    return out


def apply_predef(op, cps, start, limit):
    """Apply a predefined operation to cps[start:limit]; returns the new
    limit."""
    if op == "title":
        out = _titlecase_cps(cps, start, limit)
        cps[start:limit] = out
        return start + len(out)
    sl = cps[start:limit]
    if op == "null":
        return start + len(sl)
    if op == "remove":
        out = []
    elif op == "fullwidth_halfwidth":
        out = _fullwidth_to_halfwidth(sl)
    elif op == "halfwidth_fullwidth":
        out = _halfwidth_to_fullwidth(sl)
    elif op in ("nfc", "nfd", "nfkc", "nfkd"):
        # The baked UCD 18.0.0 tables on every path (rhoella/rhoella#470):
        # never the host unicodedata normalizer, whose Unicode version
        # follows the Python runtime (3.10 is Unicode 13.0).
        out = _normalization.normalize(op, sl)
    elif op in ("lower", "upper"):
        s = "".join(chr(x) for x in sl)
        out = [ord(x) for x in (s.lower() if op == "lower" else s.upper())]
    else:
        raise UnsupportedTransformError(
            f"unknown predefined transform {op!r}")
    cps[start:limit] = out
    return start + len(out)


# Any-Title (ICU's TitlecaseTransliterator): the first cased character
# of each word is titlecased and the rest of the word lowercased; a
# word starts at the start of the run or after an uncased,
# non-case-ignorable character (case-ignorable characters are copied
# unchanged and keep the mode); the preceding context of the run
# decides the starting mode (``cased case_ignorable*`` -> lowercase
# mode). Full case mappings are used (str.capitalize / str.lower over
# one character: ǆ -> ǅ, ß -> Ss in titlecase).
def _titlecase_cps(cps, start, limit):
    props = _unicode_properties()
    cased = props.property("Cased", False)
    ignorable = props.property("Case_Ignorable", False)

    do_title = True
    i = start - 1
    while i >= 0:
        cp = cps[i]
        if cased.member(cp):
            do_title = False
            break
        if not ignorable.member(cp):
            break
        i -= 1

    out = []
    k = start
    while k < limit:
        cp = cps[k]
        k += 1
        is_cased = cased.member(cp)
        if not is_cased and ignorable.member(cp):
            out.append(cp)
            continue
        out.extend(_case_map_one(cp, "title" if do_title else "lower"))
        do_title = not is_cased
    return out


def _case_map_one(cp, mode):
    """One code point's full case mapping (titlecase through
    str.capitalize of the single character, lowercase through
    str.lower — both full Unicode mappings)."""
    ch = chr(cp)
    mapped = ch.capitalize() if mode == "title" else ch.lower()
    return [ord(x) for x in mapped]


# --- the public surfaces ------------------------------------------------------


def listing():
    """The transform catalogue: one record per baked CLDR transform,
    sorted by id, each carrying its metadata and the ``supported`` flag
    (its rules compile and every transform it invokes is supported)."""
    out = []
    for rec in _cldr.transforms()["transforms"]:
        transform_id = rec["id"]
        supported = _supported(transform_id, "forward") and (
            rec["direction"] != "both"
            or _supported(transform_id, "backward"))
        out.append({
            "id": transform_id, "aliases": rec["aliases"],
            "backward_aliases": rec["backward_aliases"],
            "source": rec["source"], "target": rec["target"],
            "direction": rec["direction"], "visibility": rec["visibility"],
            "variant": rec.get("variant"), "draft": rec.get("draft"),
            "supported": supported,
        })
    out.sort(key=lambda h: h["id"])
    return out


def lookup(id):
    """Resolve a transform id through the baked alias index (CLDR ids,
    the BCP 47-style aliases, the backward aliases, the predefined
    operations and the CLDR script-name aliases like Hira-Latin):
    {"transform", "direction", "supported"}, or None for an unknown id."""
    key = ("" if id is None else str(id)).strip()
    if not key:
        return None

    op = _predef_op(key)
    if op is not None:
        return {"transform": PREDEF_NAMES[op], "direction": "forward",
                "supported": True}

    entry = _alias_lookup(key)
    if entry is None:
        return None

    transform_id = entry["transform"]
    direction = entry["direction"]
    return {"transform": transform_id, "direction": direction,
            "supported": _supported(transform_id, direction)}


def transliterate(text, id):
    """Apply a transform (or a predefined operation) to text. Raises
    UnknownTransformError for an id no alias names and
    UnsupportedTransformError for a known transform whose rules are
    outside the engine's scope."""
    key = ("" if id is None else str(id)).strip()
    op = _predef_op(key)
    if op is not None:
        cps = [ord(ch) for ch in ("" if text is None else str(text))]
        apply_predef(op, cps, 0, len(cps))
        return "".join(chr(cp) for cp in cps)

    entry = _alias_lookup(key)
    if entry is None:
        raise UnknownTransformError(f"unknown transform {id!r}")

    compiled = compiled_for(entry["transform"], entry["direction"])
    return compiled.apply_text("" if text is None else str(text))

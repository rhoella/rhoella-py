"""Unicode text segmentation (rhoella/rhoella#442): the UAX #29 extended
grapheme-cluster, word and sentence boundaries and the UAX #14
line-break opportunities, evaluated directly from the sealed CLDR rule
chains (rhoella-cldr data/segmentation-rules.json — the CLDR 49
common/segments/*.xml rulesets) over the sealed Unicode property tables
(data/unicode-properties.json, UCD 18.0.0). No ICU: the rules and the
properties are data. Ported from the Ruby reference
(reference/ruby/rhoella/segmentation.rb), the arbiter.

Public surfaces (rhoella/__init__.py): grapheme_boundaries,
word_boundaries, sentence_boundaries, line_break_opportunities and
segment. Boundaries are Unicode scalar-value (code point) offsets into
the text — the Python character index — so an astral character (an
emoji, a CJK extension-B ideograph) counts as one and text[:offset]
slices at a boundary.

== The rule notation (TR35 Part 5, Segmentations)

A ruleset is an ordered list of ``$name = pattern`` variable definitions
(evaluated in order: a later definition of the same id redefines the
name and may reference the previous value) and an ordered rule list. A
boundary rule carries exactly one marker: ``÷`` (break allowed) or ``×``
(no break); the pattern left of the marker must match a suffix of the
text before the boundary and the pattern right of it a prefix starting
at the boundary. The rules are evaluated in numeric id order — as a
decimal number, so 8 < 8.1 < 9 < 15.3 < 15.11 — and the first match
decides. Start-of-text ÷ and ÷ end-of-text are implicit; when no rule
matches the implicit Any ÷ Any breaks.

A locale section appends its variable definitions to the root variables
and merges its rules by id (a later definition wins), then the merged
chain is evaluated in numeric id order. The locale is resolved through
the subtag ladder; a locale with no override section uses the root chain
unchanged.

Patterns: ``|`` alternation, ``( )`` grouping, ``*`` ``+`` ``?``
quantifiers, ``[ ... ]`` UnicodeSet (union by juxtaposition; ``&``
intersection and ``-`` difference left to right; leading ``^``
complement; nested sets; ``$name`` variable references; ``\\p{...}`` /
``\\P{...}`` property escapes; ``\\uXXXX`` escapes; literal characters),
bare ``\\p{...}``, ``.`` (any character), ``^`` (the start-of-text anchor
— ``$sot`` is defined as it in the line ruleset) and the ``(?!.)``
end-of-text lookahead (``$eot`` in the line ruleset). An undefined
variable reference is the empty set — CLDR 49.1's ja word rules
reference an undefined ``$FE``, so ``$FE*`` matches empty and the ja
rules reduce to their base classes.

== The two transform rules (UAX #29 §6.2, UAX #14 LB9/LB10)

  (?<X>[^SEP]) (IGN)* → ${X}    the ignore rule: X (IGN)* is treated
                                as X. At the rule's position the pair
                                rule (¬SEP) × IGN marks every boundary
                                before an ignore character attached to a
                                base as no-break; every rule after it
                                sees each attached ignore character as
                                its base character.
  ( $CM | $ZWJ ) → A            the remap rule: an ignore character no
                                base absorbed (at the start of the text
                                or after a SEP character) is treated as
                                class A (= AL) by the later rules.

Compiled rulesets live in the Context layer (./context.py, the
segmentation memo), so a source change (set_cldr_data) drops them with
the rest of the compiled CLDR state; the sealed artifacts are read
through the read-only Data layer (./data.py).
"""
from __future__ import annotations

import re
from fractions import Fraction

from . import cldr as _cldr
from .cldr import CldrError
from .context import Context

KINDS = ("grapheme", "word", "sentence", "line")

# The kind argument aliases (strings accepted).
KIND_ALIASES = {
    "grapheme": "grapheme", "graphemes": "grapheme",
    "grapheme_cluster": "grapheme", "grapheme_clusters": "grapheme",
    "word": "word", "words": "word",
    "sentence": "sentence", "sentences": "sentence",
    "line": "line", "lines": "line",
}

# The last Unicode scalar value.
MAX_CP = 0x10FFFF

# The remap target aliases: CLDR writes the LB10 target as the letter A
# — UAX #14's "treat as AL" (the $AL variable).
REMAP_TARGETS = {"A": "AL"}

# The code point a remapped position is classified as: a plain Latin
# letter (Line_Break=AL, gc=Ll, East_Asian_Width=Na — none of the other
# properties the line rules test), so every rule atom sees the remapped
# character as an ordinary AL character.
REMAP_REPRESENTATIVE = 0x61  # 'a'

_WHITESPACE = " \t\n\r\f\v"
_NAME_RE = re.compile(r"[A-Za-z0-9_]+")
_MARKER_RE = re.compile(r"[×÷]")


class ClassSet:
    """A set of Unicode scalar values as sorted, disjoint, inclusive
    [lo, hi] ranges — the UnicodeSet subset the baked rules use."""

    __slots__ = ("ranges",)

    def __init__(self, ranges):
        self.ranges = self._normalize(ranges)

    @classmethod
    def universe(cls):
        return cls([(0, MAX_CP)])

    @classmethod
    def empty(cls):
        return cls([])

    @staticmethod
    def _normalize(ranges):
        if not ranges:
            return ()
        ordered = sorted((int(lo), int(hi)) for lo, hi in ranges)
        out = [[ordered[0][0], ordered[0][1]]]
        for lo, hi in ordered[1:]:
            last = out[-1]
            if lo <= last[1] + 1:
                if hi > last[1]:
                    last[1] = hi
            else:
                out.append([lo, hi])
        return tuple((lo, hi) for lo, hi in out)

    def union(self, other):
        return ClassSet(list(self.ranges) + list(other.ranges))

    def intersect(self, other):
        out = []
        a = self.ranges
        b = other.ranges
        i = 0
        j = 0
        while i < len(a) and j < len(b):
            lo = a[i][0] if a[i][0] > b[j][0] else b[j][0]
            hi = a[i][1] if a[i][1] < b[j][1] else b[j][1]
            if lo <= hi:
                out.append((lo, hi))
            if a[i][1] < b[j][1]:
                i += 1
            else:
                j += 1
        return ClassSet(out)

    def difference(self, other):
        out = []
        b = other.ranges
        for lo, hi in self.ranges:
            cur = lo
            for blo, bhi in b:
                if blo > hi:
                    break
                if bhi < cur:
                    continue
                if cur < blo:
                    out.append((cur, blo - 1))
                cur = bhi + 1
                if cur > hi:
                    break
            if cur <= hi:
                out.append((cur, hi))
        return ClassSet(out)

    def complement(self):
        out = []
        cur = 0
        for lo, hi in self.ranges:
            if cur < lo:
                out.append((cur, lo - 1))
            cur = hi + 1
        if cur <= MAX_CP:
            out.append((cur, MAX_CP))
        return ClassSet(out)

    def member(self, cp):
        r = self.ranges
        lo = 0
        hi = len(r) - 1
        while lo <= hi:
            mid = (lo + hi) >> 1
            a, b = r[mid]
            if cp < a:
                hi = mid - 1
            elif cp > b:
                lo = mid + 1
            else:
                return True
        return False


# --- the rule AST node types ------------------------------------------------


class CharClass:
    """A single-character class; mask is its bit in the per-ruleset
    class registry (assigned by Ruleset after compilation)."""

    __slots__ = ("set", "mask")

    def __init__(self, value):
        self.set = value
        self.mask = 0


class Anchor:
    """Zero-width anchors: ^ (start of text) and the (?!.) lookahead
    (end of text)."""

    __slots__ = ("kind",)

    def __init__(self, kind):
        self.kind = kind

    def at(self, pos, n):
        return pos == 0 if self.kind == "sot" else pos == n


SOT = Anchor("sot")
EOT = Anchor("eot")


class Seq:
    """A concatenation; rev is the children in reverse (left-context
    matching scans the pattern right to left)."""

    __slots__ = ("children", "rev")

    def __init__(self, children):
        self.children = children
        self.rev = list(reversed(children))


class Alt:
    __slots__ = ("children",)

    def __init__(self, children):
        self.children = children


class Rep:
    __slots__ = ("child", "min", "max")

    def __init__(self, child, min, max):
        self.child = child
        self.min = min
        self.max = max


class Properties:
    """Resolves \\p{...} / \\P{...} property escapes against the sealed
    unicode-properties.json artifact (UCD 18.0.0): properties keyed by
    canonical name, values by canonical value name, with the UCD alias
    tables; a lone name is a binary property (\\p{Extended_Pictographic}
    → True) or a Script value (\\p{Hiragana} → Script=Hiragana)."""

    def __init__(self, artifact):
        self._props = artifact["properties"]
        self._prop_aliases = artifact.get("property_aliases") or {}
        self._value_aliases = artifact.get("value_aliases") or {}
        self._cache = {}

    def property(self, text, negated):
        value = self._lookup(text)
        return value.complement() if negated else value

    def _lookup(self, text):
        if text in self._cache:
            return self._cache[text]
        value = self._build(text)
        self._cache[text] = value
        return value

    def _build(self, text):
        parts = text.split("=", 1)
        name = parts[0].strip()
        value = parts[1].strip() if len(parts) == 2 else None
        prop = self._prop_aliases.get(name, name)
        if prop not in self._props:
            script = self._script_value(name)
            if script is None:
                raise CldrError(
                    f"segmentation: unknown Unicode property {name!r}")
            return self._from_table("Script", script)
        if value is None:
            if "True" in self._props[prop]:
                return self._from_table(prop, "True")
            raise CldrError(
                f"segmentation: property {name!r} needs a value")
        aliases = self._value_aliases.get(prop)
        canon = aliases.get(value, value) if aliases else value
        if canon not in self._props[prop]:
            raise CldrError(
                f"segmentation: unknown value {value!r} for property {prop}")
        return self._from_table(prop, canon)

    def _script_value(self, name):
        aliases = self._value_aliases.get("Script") or {}
        canon = aliases.get(name, name)
        return canon if canon in self._props["Script"] else None

    def _from_table(self, prop, value):
        return ClassSet(self._props[prop][value])


class Parser:
    """The rule-syntax parser: pattern text → AST, resolving variables
    through the supplied resolver (a callable name → AST; an undefined
    variable is the empty set). Every CharClass node it creates is
    collected in ``classes`` for the ruleset's class registry."""

    def __init__(self, properties, classes, resolver):
        self.properties = properties
        self.classes = classes
        self.resolver = resolver
        self.text = ""
        self.pos = 0

    def parse(self, text):
        self.text = text
        self.pos = 0
        node = self.parse_alt()
        self.skip_ws()
        if self.pos < len(self.text):
            self.syntax(f"trailing {self.text[self.pos:]!r}")
        return node

    def syntax(self, message):
        raise CldrError(
            f"segmentation: rule syntax error: {message} in {self.text!r}")

    def peek(self):
        return self.text[self.pos] if self.pos < len(self.text) else None

    def skip_ws(self):
        while self.pos < len(self.text) and self.text[self.pos] in _WHITESPACE:
            self.pos += 1

    def expect(self, char):
        self.skip_ws()
        if self.peek() != char:
            self.syntax(f"expected {char!r}")
        self.pos += 1

    def parse_alt(self):
        alts = [self.parse_seq()]
        while True:
            self.skip_ws()
            if self.peek() != "|":
                break
            self.pos += 1
            alts.append(self.parse_seq())
        return alts[0] if len(alts) == 1 else Alt(alts)

    def parse_seq(self):
        items = []
        while True:
            self.skip_ws()
            c = self.peek()
            if c is None or c == "|" or c == ")":
                break
            node = self.parse_atom()
            self.skip_ws()
            q = self.peek()
            if q == "*":
                self.pos += 1
                node = Rep(node, 0, None)
            elif q == "+":
                self.pos += 1
                node = Rep(node, 1, None)
            elif q == "?":
                self.pos += 1
                node = Rep(node, 0, 1)
            items.append(node)
        return Seq(items)

    def parse_atom(self):
        c = self.peek()
        if c == "(":
            self.pos += 1
            node = self.parse_alt()
            self.expect(")")
            return node
        if c == "[":
            return self.class_node(self.parse_set())
        if c == "\\":
            return self.class_node(self.parse_escape_set())
        if c == "$":
            self.pos += 1
            return self.lookup_var(self.parse_name())
        if c == ".":
            self.pos += 1
            return self.class_node(ClassSet.universe())
        if c == "^":
            self.pos += 1
            return SOT
        self.syntax(f"unexpected {c!r}")

    def class_node(self, value):
        node = CharClass(value)
        self.classes.append(node)
        return node

    def parse_name(self):
        m = _NAME_RE.match(self.text, self.pos)
        if not m:
            self.syntax("variable name expected")
        self.pos = m.end()
        return m.group(0)

    def lookup_var(self, name):
        """A variable reference in pattern position: the resolver's AST
        node; an undefined variable is the empty set."""
        node = self.resolver(name)
        return node if node is not None else self.class_node(ClassSet.empty())

    def parse_escape_set(self):
        """A \\p{...} / \\P{...} escape or \\uXXXX / escaped literal, as
        a set."""
        if self.text[self.pos:self.pos + 2] in ("\\p", "\\P"):
            negated = self.text[self.pos + 1] == "P"
            self.pos += 2
            self.expect("{")
            close = self.text.find("}", self.pos)
            if close < 0:
                self.syntax("unterminated property escape")
            name = self.text[self.pos:close]
            self.pos = close + 1
            return self.properties.property(name, negated)

        self.pos += 1
        cp = self.escaped_char()
        return ClassSet([(cp, cp)])

    def escaped_char(self):
        """The character after a backslash: \\uXXXX, \\u{...}, \\x{...}
        or a literal (quoted) character."""
        c = self.peek()
        if c is None:
            self.syntax("unterminated escape")
        if c == "u":
            nxt = self.text[self.pos + 1:self.pos + 2]
            if nxt and nxt in "0123456789abcdefABCDEF":
                return self.four_hex()
            return self.bracketed_hex(4)
        if c == "x":
            return self.bracketed_hex(2)
        self.pos += 1
        return ord(c)

    def four_hex(self):
        self.pos += 1
        hex_digits = self.text[self.pos:self.pos + 4]
        if not re.fullmatch(r"[0-9A-Fa-f]{4}", hex_digits):
            self.syntax("\\u escape needs four hex digits")
        self.pos += 4
        return int(hex_digits, 16)

    def bracketed_hex(self, minimum):
        self.pos += 1
        if self.peek() != "{":
            self.syntax("expected {")
        close = self.text.find("}", self.pos)
        if close < 0:
            self.syntax("unterminated hex escape")
        hex_digits = self.text[self.pos + 1:close]
        if not re.fullmatch(r"[0-9A-Fa-f]{1,6}", hex_digits):
            self.syntax("bad hex escape")
        cp = int(hex_digits, 16)
        if cp > MAX_CP or len(hex_digits) < minimum:
            self.syntax("code point out of range")
        self.pos = close + 1
        return cp

    def parse_set(self):
        """[ ... ] — UnicodeSet: union by juxtaposition, ``&``
        intersection and ``-`` difference left to right, ``^``
        complement."""
        self.expect("[")
        self.skip_ws()
        negate = False
        if self.peek() == "^":
            negate = True
            self.pos += 1
            self.skip_ws()
        acc = None
        while True:
            self.skip_ws()
            c = self.peek()
            if c is None:
                self.syntax("unterminated set")
            if c == "]":
                self.pos += 1
                break
            if c in ("&", "-") and acc is not None:
                self.pos += 1
                rhs = self.parse_set_item()
                acc = acc.intersect(rhs) if c == "&" else acc.difference(rhs)
            else:
                item = self.parse_set_item()
                acc = acc.union(item) if acc is not None else item
        if acc is None:
            acc = ClassSet.empty()
        return acc.complement() if negate else acc

    def parse_set_item(self):
        self.skip_ws()
        c = self.peek()
        if c == "[":
            return self.parse_set()
        if c == "\\":
            return self.parse_escape_set()
        if c == "$":
            self.pos += 1
            node = self.resolver(self.parse_name())
            return ClassSet.empty() if node is None else self.to_set(node)
        if c is None:
            self.syntax("unterminated set")
        self.pos += 1
        cp = ord(c)
        return ClassSet([(cp, cp)])

    def to_set(self, node):
        if isinstance(node, CharClass):
            return node.set
        if isinstance(node, Alt):
            acc = ClassSet.empty()
            for child in node.children:
                acc = acc.union(self.to_set(child))
            return acc
        if isinstance(node, Seq):
            if len(node.children) != 1:
                self.syntax("sequence in set context")
            return self.to_set(node.children[0])
        self.syntax(f"non-class in set context ({type(node).__name__})")


# --- compiled rule pattern nodes --------------------------------------------


class CPatClass:
    __slots__ = ("mask",)

    def __init__(self, mask):
        self.mask = mask


class CPatStar:
    __slots__ = ("mask",)

    def __init__(self, mask):
        self.mask = mask


class CPatPlus:
    __slots__ = ("mask",)

    def __init__(self, mask):
        self.mask = mask


class CPatMaybe:
    __slots__ = ("mask",)

    def __init__(self, mask):
        self.mask = mask


class CPatAnchor:
    __slots__ = ("kind",)

    def __init__(self, kind):
        self.kind = kind


class CPatSeq:
    __slots__ = ("elements",)

    def __init__(self, elements):
        self.elements = elements


class CPatAlt:
    __slots__ = ("elements",)

    def __init__(self, elements):
        self.elements = elements


class CPatRep:
    __slots__ = ("child", "min", "max")

    def __init__(self, child, min, max):
        self.child = child
        self.min = min
        self.max = max


class Ruleset:
    """A compiled ruleset for one break kind and (resolved) locale: the
    merged rule chain, the class registry and the per-code-point flag
    cache. One instance lives per Context."""

    def __init__(self, kind, locale, artifact, props_artifact):
        self.kind = kind
        self.locale = locale
        self.properties = Properties(props_artifact)
        self.var_defs = {}
        self.var_values = {}
        self.var_resolving = []
        self.classes = []
        self.steps = []
        self.ignore = None
        self.remap = None
        self.cap_node = None
        self.ign_node = None
        self.remap_node = None
        self.compile(artifact)
        self.assign_masks()

    def boundaries(self, text):
        """The boundary offsets (Unicode code point indices) of text.
        For the UAX #29 kinds (grapheme, word, sentence) the list always
        starts with 0 and ends with the text length — [0] for the empty
        text. The UAX #14 line opportunities have no start offset (LB2:
        never break at the start of text; LB3: always break at the end)
        — the list is every break position in (0, n], ending with n;
        [] for the empty text."""
        cps = [ord(ch) for ch in text]
        n = len(cps)
        if n == 0:
            return [] if self.kind == "line" else [0]

        raw = [self.flags_for(cp) for cp in cps]
        if self.ignore is not None:
            attached = self.attachment_map(raw)
            unit_flags, pos_to_unit = self.build_units(raw, attached)
            un = len(unit_flags)
        else:
            attached = None
            pos_to_unit = None
            unit_flags = raw
            un = n

        out = [] if self.kind == "line" else [0]
        p = 1
        while p < n:
            if self.break_at(p, attached, pos_to_unit, raw, n, unit_flags, un):
                out.append(p)
            p += 1
        out.append(n)
        return out

    def segments(self, text):
        """The substrings between consecutive boundary offsets."""
        if not text:
            return []
        bounds = self.boundaries(text)
        if not bounds or bounds[0] != 0:
            bounds = [0] + bounds
        return [text[a:b] for a, b in zip(bounds, bounds[1:])]

    # --- compilation -------------------------------------------------------

    def compile(self, artifact):
        root = artifact["rulesets"].get(self.kind)
        if root is None:
            raise CldrError(
                f"segmentation: no {self.kind} ruleset in segmentation-rules.json")

        loc = None
        if self.locale:
            loc = artifact.get("locales", {}).get(self.locale, {}).get(self.kind)

        for v in root.get("variables", []):
            self.var_defs.setdefault(v["id"], []).append(v["definition"])
        for v in (loc or {}).get("variables", []):
            self.var_defs.setdefault(v["id"], []).append(v["definition"])

        merged = {}
        for r in root.get("rules", []):
            merged[r["id"]] = r["rule"]
        for r in (loc or {}).get("rules", []):
            merged[r["id"]] = r["rule"]

        for rule_id in sorted(merged, key=_numeric_id):
            text = merged[rule_id]
            text = "" if text is None else str(text)
            if not text.strip():
                continue  # an empty rule deletes the rule
            num = _numeric_id(rule_id)
            if "→" in text:
                self.compile_transform(rule_id, num, text)
            else:
                self.compile_boundary(num, text)

        ignore_num = self.ignore["num"] if self.ignore else None
        for step in self.steps:
            if step["type"] == "rule":
                step["raw"] = ignore_num is None or step["num"] < ignore_num

        if self.remap and not self.ignore:
            raise CldrError(
                "segmentation: remap rule without an ignore rule")

    def _parser(self, cur_name=None, cur_idx=None):
        return Parser(
            self.properties, self.classes,
            lambda name: self.lookup_variable(name, cur_name, cur_idx))

    def lookup_variable(self, name, cur_name, cur_idx):
        """Variable resolution (the TR35 inheritance as textual
        substitution, the semantics the CLDR locale overrides rely on):
        a reference to $X anywhere resolves to the FINAL definition of
        $X — the locale's redefinition — so root variables that mention
        $X see the locale's class. A self-reference inside a definition
        resolves to the PREVIOUS definition of the same variable; with
        none, or a variable defined nowhere ($FE), the empty set."""
        id_ = "$" + name
        if cur_name is not None and id_ == cur_name:
            return self.var_value(id_, cur_idx - 1)
        return self.var_value(id_, None)

    def var_value(self, name, index):
        defs = self.var_defs.get(name)
        if not defs:
            return None
        idx = len(defs) - 1 if index is None else index
        if idx < 0:
            return None
        key = (name, idx)
        if key in self.var_values:
            return self.var_values[key]
        if key in self.var_resolving:
            raise CldrError(
                f"segmentation: circular variable definition ${name}")
        self.var_resolving.append(key)
        try:
            text = defs[idx].strip()
            node = EOT if text == "(?!.)" else self._parser(name, idx).parse(text)
            self.var_values[key] = node
            return node
        finally:
            self.var_resolving.pop()

    def compile_boundary(self, num, text):
        m = _MARKER_RE.search(text)
        if not m:
            raise CldrError(
                f"segmentation: rule without a break marker: {text!r}")
        idx = m.start()
        symbol = text[idx]
        left = self._parser().parse(text[:idx])
        right = self._parser().parse(text[idx + 1:])
        self.steps.append({"type": "rule", "num": num,
                           "no_break": symbol == "×",
                           "left_ast": left, "right_ast": right})

    def compile_transform(self, rule_id, num, text):
        arrow = text.index("→")
        lhs = text[:arrow].strip()
        rhs = text[arrow + 1:].strip()
        if lhs.startswith("(?<X>"):
            self.compile_ignore(rule_id, num, lhs, rhs)
        else:
            self.compile_remap(rule_id, num, lhs, rhs)

    def compile_ignore(self, rule_id, num, lhs, rhs):
        """(?<X>[^SEP]) (IGN)* → ${X}"""
        inner, rest = self.split_named_capture(lhs)
        s = rest.strip()
        if not (s.startswith("(") and s.endswith(")*") and rhs == "${X}"):
            raise CldrError(
                f"segmentation: unsupported transform rule {rule_id!r}: {lhs}")
        capture = self._parser().parse(inner)
        ignore = self._parser().parse(s[1:-2])
        if self.ignore:
            raise CldrError(
                f"segmentation: ignore rule {rule_id!r} has two ignore rules")
        self.ignore = {"num": num, "capture": _to_set(capture),
                       "ignore": _to_set(ignore)}
        self.cap_node = self.register_class(self.ignore["capture"])
        self.ign_node = self.register_class(self.ignore["ignore"])
        self.steps.append({"type": "pair", "num": num})

    def compile_remap(self, rule_id, num, lhs, rhs):
        """( $CM | $ZWJ ) → A"""
        if rhs.startswith("$"):
            target_name = rhs[1:]
        else:
            target_name = REMAP_TARGETS.get(rhs)
        target_node = self.var_value("$" + target_name, None) if target_name else None
        if target_node is None:
            raise CldrError(
                f"segmentation: unsupported remap rule {rule_id!r} "
                f"(target {rhs!r})")
        lhs_set = _to_set(self._parser().parse(lhs))
        target = _to_set(target_node)
        if not target.member(REMAP_REPRESENTATIVE):
            raise CldrError(
                f"segmentation: remap target {rhs!r} lacks the representative "
                f"code point")
        self.remap = {"num": num, "target": target}
        self.remap_node = self.register_class(lhs_set)
        self.steps.append({"type": "remap", "num": num})

    def register_class(self, value):
        node = CharClass(value)
        self.classes.append(node)
        return node

    def split_named_capture(self, lhs):
        open_idx = lhs.index("(?<X>")
        start = open_idx + 5
        depth = 0
        i = open_idx
        while i < len(lhs):
            ch = lhs[i]
            if ch == "[":
                close = lhs.find("]", i)
                if close < 0:
                    raise CldrError(
                        f"segmentation: unterminated set in {lhs!r}")
                i = close + 1
                continue
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return lhs[start:i], lhs[i + 1:]
            i += 1
        raise CldrError(f"segmentation: unterminated capture in {lhs!r}")

    def assign_masks(self):
        for i, c in enumerate(self.classes):
            c.mask = 1 << i
        self.cap_mask = self.cap_node.mask if self.cap_node is not None else None
        self.ign_mask = self.ign_node.mask if self.ign_node is not None else None
        self.remap_mask = (self.remap_node.mask
                           if self.remap_node is not None else None)
        self.cp_cache = {}
        self.remap_flags = self.flags_for(REMAP_REPRESENTATIVE) if self.remap else 0
        for step in self.steps:
            if step["type"] != "rule":
                continue
            step["left"] = self.compile_pattern(step["left_ast"], -1)
            step["right"] = self.compile_pattern(step["right_ast"], 1)
            del step["left_ast"]
            del step["right_ast"]

    # --- runtime -----------------------------------------------------------

    def flags_for(self, cp):
        if cp in self.cp_cache:
            return self.cp_cache[cp]
        mask = 0
        for c in self.classes:
            if c.set.member(cp):
                mask |= c.mask
        if len(self.cp_cache) < 65536:
            self.cp_cache[cp] = mask
        return mask

    def attachment_map(self, raw):
        """The attachment map of the ignore rule: position i is attached
        when it is an ignore character whose previous raw character
        matches the capture class ([^SEP]) — the pair rule (¬SEP) × IGN
        holds at the boundary i-1 | i."""
        n = len(raw)
        attached = [False] * n
        i = 1
        while i < n:
            if (raw[i] & self.ign_mask) != 0 and (raw[i - 1] & self.cap_mask) != 0:
                attached[i] = True
            i += 1
        return attached

    def build_units(self, raw, attached):
        """The resolved unit sequence the post-ignore rules match on: one
        unit per base character with its attached ignore characters
        collapsed into it (UAX #29 §6.2's "treat X (IGN)* as X"); an
        unattached ignore character matching the remap rule's left side
        is a unit of its own classified as the remap target (UAX #14
        LB10: "treat any remaining CM or ZWJ as AL"); every other
        character is a unit of its raw flags. pos_to_unit maps an
        original boundary position to the unit boundary index."""
        n = len(raw)
        flags = []
        pos_to_unit = [0] * (n + 1)
        i = 0
        while i < n:
            pos_to_unit[i] = len(flags)
            if not attached[i]:
                unit = raw[i]
                if (self.remap_mask and (unit & self.ign_mask) != 0
                        and (unit & self.remap_mask) != 0):
                    unit = self.remap_flags
                flags.append(unit)
            i += 1
        pos_to_unit[n] = len(flags)
        return flags, pos_to_unit

    def break_at(self, p, attached, pos_to_unit, raw, n, unit_flags, un):
        """The boundary decision at position p (between p - 1 and p): the
        first matching step wins (× → no break, ÷ → break). Rules before
        the ignore rule match the raw character sequence at p; the pair
        rule (at the ignore rule's position) is the no-break of a
        boundary inside a unit (attached[p]); rules after it match the
        collapsed unit sequence at the boundary's unit index; the remap
        rule decides no boundary; when no step matches, the implicit
        Any ÷ Any breaks."""
        for step in self.steps:
            kind = step["type"]
            if kind == "remap":
                continue
            if kind == "pair":
                if attached[p]:
                    return False
                continue
            if step["raw"]:
                matched = self.match_rule(step, p, raw, n)
            else:
                matched = self.match_rule(step, pos_to_unit[p], unit_flags, un)
            if matched:
                return not step["no_break"]
        return True

    def match_rule(self, step, pos, flags, n):
        left = step["left"]
        if isinstance(left, CPatClass):
            idx = pos - 1
            if not (0 <= idx < n and (flags[idx] & left.mask) != 0):
                return False
        else:
            if not self.match_cpat(left, pos, -1, flags, n, _TRUE):
                return False
        right = step["right"]
        if isinstance(right, CPatClass):
            idx = pos
            if not (0 <= idx < n and (flags[idx] & right.mask) != 0):
                return False
            return True
        return self.match_cpat(right, pos, 1, flags, n, _TRUE)

    # --- compiled pattern matching -----------------------------------------

    def compile_pattern(self, node, direction):
        """Compile a rule-side AST into a CPat for the scan direction
        ``direction`` (+1 right: sequence order; -1 left: reversed)."""
        if isinstance(node, CharClass):
            return CPatClass(node.mask)
        if isinstance(node, Anchor):
            return CPatAnchor(node)
        if isinstance(node, Alt):
            kids = [self.compile_pattern(c, direction) for c in node.children]
            if all(isinstance(k, CPatClass) for k in kids):
                mask = 0
                for k in kids:
                    mask |= k.mask
                return CPatClass(mask)
            return CPatAlt(kids)
        if isinstance(node, Seq):
            ordered = node.children if direction == 1 else node.rev
            kids = [self.compile_pattern(c, direction) for c in ordered]
            if not kids:
                return CPatSeq(kids)
            if len(kids) == 1:
                return kids[0]
            return CPatSeq(kids)
        if isinstance(node, Rep):
            child = self.compile_pattern(node.child, direction)
            if isinstance(child, CPatClass):
                if node.min == 0 and node.max is None:
                    return CPatStar(child.mask)
                if node.min == 1 and node.max is None:
                    return CPatPlus(child.mask)
                if node.min == 0 and node.max == 1:
                    return CPatMaybe(child.mask)
            return CPatRep(child, node.min, node.max)
        raise CldrError(
            f"segmentation: unknown rule node {type(node).__name__}")

    def match_cpat(self, pat, pos, direction, flags, n, cont):
        """Match a compiled pattern anchored at pos, scanning in
        direction; ``cont`` is called with each position after a
        complete match and its truthiness decides success."""
        if isinstance(pat, CPatClass):
            idx = pos if direction == 1 else pos - 1
            if not (0 <= idx < n and (flags[idx] & pat.mask) != 0):
                return False
            return bool(cont(pos + direction))
        if isinstance(pat, CPatStar):
            return self.match_star(pat.mask, pos, direction, flags, n, cont)
        if isinstance(pat, CPatPlus):
            idx = pos if direction == 1 else pos - 1
            if not (0 <= idx < n and (flags[idx] & pat.mask) != 0):
                return False
            return self.match_star(pat.mask, pos + direction, direction,
                                   flags, n, cont)
        if isinstance(pat, CPatMaybe):
            idx = pos if direction == 1 else pos - 1
            if 0 <= idx < n and (flags[idx] & pat.mask) != 0:
                if cont(pos + direction):
                    return True
            return bool(cont(pos))
        if isinstance(pat, CPatAnchor):
            return bool(cont(pos)) if pat.kind.at(pos, n) else False
        if isinstance(pat, CPatSeq):
            return self.match_seq(pat.elements, 0, pos, direction, flags, n, cont)
        if isinstance(pat, CPatAlt):
            for element in pat.elements:
                if self.match_cpat(element, pos, direction, flags, n, cont):
                    return True
            return False
        if isinstance(pat, CPatRep):
            return self.match_rep(pat, 0, pos, direction, flags, n, cont)
        return False

    def match_seq(self, elements, i, pos, direction, flags, n, cont):
        if i == len(elements):
            return bool(cont(pos))

        def next_step(np):
            return self.match_seq(elements, i + 1, np, direction, flags, n, cont)

        return bool(self.match_cpat(elements[i], pos, direction, flags, n,
                                    next_step))

    def match_star(self, mask, pos, direction, flags, n, cont):
        """Zero-or-more of one class: greedy run walk with backtracking."""
        if direction == 1:
            q = pos
            while q < n and (flags[q] & mask) != 0:
                q += 1
            while q >= pos:
                if cont(q):
                    return True
                q -= 1
        else:
            q = pos
            while q > 0 and (flags[q - 1] & mask) != 0:
                q -= 1
            while q <= pos:
                if cont(q):
                    return True
                q += 1
        return False

    def match_rep(self, rep, count, pos, direction, flags, n, cont):
        if rep.max is None or count < rep.max:
            def step(np):
                if np == pos:
                    return (count + 1 >= rep.min) and bool(cont(np))
                return self.match_rep(rep, count + 1, np, direction,
                                      flags, n, cont)

            if self.match_cpat(rep.child, pos, direction, flags, n, step):
                return True
        return (count >= rep.min) and bool(cont(pos))


def _TRUE(_pos):
    return True


def _numeric_id(rule_id):
    """Numeric id order: the ids are decimal numbers (8 < 8.1 < 9 <
    15.3 < 15.11)."""
    try:
        return Fraction(str(rule_id))
    except (ValueError, TypeError, ZeroDivisionError):
        raise CldrError(
            f"segmentation: rule id {rule_id!r} is not numeric") from None


def _to_set(node):
    if isinstance(node, CharClass):
        return node.set
    if isinstance(node, Alt):
        acc = ClassSet.empty()
        for child in node.children:
            acc = acc.union(_to_set(child))
        return acc
    if isinstance(node, Seq):
        if len(node.children) != 1:
            raise CldrError("segmentation: sequence in set context")
        return _to_set(node.children[0])
    raise CldrError(
        f"segmentation: non-class in set context ({type(node).__name__})")


def _resolve_locale(locale, rules):
    """The locale override through the subtag ladder (the baked locales
    section keys); None when no section applies (the root chain) — a
    locale with no override inherits the root rules."""
    if locale is None:
        return None
    keys = rules.get("locales", {}).keys()
    parts = str(locale).replace("_", "-").split("-")
    while parts:
        candidate = "-".join(parts)
        if candidate in keys:
            return candidate
        parts.pop()
    return None


def ruleset(kind, locale=None):
    """The compiled ruleset for a kind and locale argument: cached in the
    Context layer (dropped with the rest of the compiled CLDR state when
    the source changes)."""
    name = KIND_ALIASES.get(str(kind))
    if name is None:
        raise ValueError(
            f"unknown segmentation kind {kind!r} "
            f"(kinds: {', '.join(KINDS)})")
    rules = _cldr.segmentation_rules()
    loc = _resolve_locale(locale, rules)
    key = (name, loc)
    cached = Context.segmentation.get(key)
    if cached is None:
        cached = Ruleset(name, loc, rules, _cldr.unicode_properties())
        Context.segmentation[key] = cached
    return cached


def boundaries(kind, text, locale=None):
    """The boundary offsets of text for a break kind (the public
    surfaces call this): a list of code point indices — always including
    0 and the text length for the UAX #29 kinds; [0] for the empty text
    (and [] for the line opportunities, which exclude 0 and end at the
    text length)."""
    return ruleset(kind, locale).boundaries(str(text))


def segments(kind, text, locale=None):
    """The segments of text (the substrings between consecutive boundary
    offsets)."""
    return ruleset(kind, locale).segments(str(text))

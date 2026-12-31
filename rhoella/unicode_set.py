"""The shared Unicode set and property machinery of the CLDR-driven
engines (rhoella/rhoella#442, #445): a set of Unicode scalar values as
sorted disjoint inclusive [lo, hi] ranges with the UnicodeSet algebra,
and the \\p{...} / \\P{...} property-escape resolver over the sealed
unicode-properties.json artifact (UCD 18.0.0).

Shared by ./segmentation.py (the UAX #29 / #14 rule engine) and
./transforms.py (the CLDR transform rule engine), mirroring the Ruby
reference's reference/ruby/rhoella/unicode_set.rb.
"""
from __future__ import annotations

from .cldr import CldrError

MAX_CP = 0x10FFFF


class UnicodeSet:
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
        return UnicodeSet(list(self.ranges) + list(other.ranges))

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
        return UnicodeSet(out)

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
        return UnicodeSet(out)

    def complement(self):
        out = []
        cur = 0
        for lo, hi in self.ranges:
            if cur < lo:
                out.append((cur, lo - 1))
            cur = hi + 1
        if cur <= MAX_CP:
            out.append((cur, MAX_CP))
        return UnicodeSet(out)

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

    def __eq__(self, other):
        return isinstance(other, UnicodeSet) and self.ranges == other.ranges

    def __hash__(self):
        return hash(self.ranges)


class UnicodeProperties:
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
        if prop in self._props:
            if value is None:
                if "True" in self._props[prop]:
                    return self._from_table(prop, "True")
                raise CldrError(f"property {name!r} needs a value")
            aliases = self._value_aliases.get(prop)
            canon = aliases.get(value, value) if aliases else value
            if canon not in self._props[prop]:
                raise CldrError(
                    f"unknown value {value!r} for property {prop}")
            return self._from_table(prop, canon)

        # A bare name that is not a property: a General_Category value
        # ([:L:], [:Nd:], [:Uppercase_Letter:]) or a Script value
        # ([:Latin:], [:Hiragana:]) — the UnicodeSet shorthand.
        if value is None:
            for table in ("General_Category", "Script"):
                aliases = self._value_aliases.get(table) or {}
                canon = aliases.get(name, name)
                if canon in self._props.get(table, {}):
                    return self._from_table(table, canon)
        raise CldrError(f"unknown Unicode property {name!r}")

    def _from_table(self, prop, value):
        return UnicodeSet(self._props[prop][value])

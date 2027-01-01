"""Locale-aware Unicode 18.0.0 case mapping (rhoella/rhoella#495,
rhoella/rhoella#496).

The full case mappings of the Unicode Character Database — the simple
one-to-one mappings of UnicodeData.txt, the unconditional and
conditional entries of SpecialCasing.txt, and the full case folding of
CaseFolding.txt — read from the sealed ``casing.json`` artifact
(rhoella-cldr 0.2.58). The conditional rules (Final_Sigma,
After_Soft_Dotted, More_Above, Before_Dot, After_I, Not_Before_Dot)
read the Unicode properties from the sealed ``unicode-properties.json``
artifact: Cased, Case_Ignorable, Soft_Dotted and the canonical
combining classes. No host ``str.upper()``/``str.lower()`` or
normalizer is consulted: the tables are the data.

Public surface (``rhoella.case_map``): ``case_map(text, locale, kind)``
with kind ``upper``, ``lower``, ``title`` or ``fold``. The language
subtag of locale selects the SpecialCasing language entries (tr, az,
lt); everything else uses the root mappings. The tables are the shared
Data layer (``Cldr.casing`` / ``Cldr.unicode_properties``); the parsed
lookup tables are compiled state in the Context layer
(``Context.case_map``), dropped with the data source.
"""
from __future__ import annotations

from . import cldr as _cldr
from .context import Context

TYPES = ("upper", "lower", "title", "fold")
TURKIC = ("tr", "az")


def _hex(token: str) -> int:
    return int(token.removeprefix("U+"), 16)


def _in_ranges(ranges: list, cp: int) -> bool:
    """Binary search of a sorted [lo, hi] range list (the property
    tables of unicode-properties.json)."""
    lo = 0
    hi = len(ranges) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        start, stop = ranges[mid]
        if cp < start:
            hi = mid - 1
        elif cp > stop:
            lo = mid + 1
        else:
            return True
    return False


class _Tables:
    """The parsed casing tables: integer-keyed maps built once per
    Context from the sealed artifacts. Upper/lower/title map a code
    point to one code point; special entries select by language and
    condition, and an empty mapping list is a deletion."""

    def __init__(self, casing: dict, props: dict):
        simple = casing.get("simple") or {}
        self.simple_upper = self._parse_simple(simple.get("upper"))
        self.simple_lower = self._parse_simple(simple.get("lower"))
        self.simple_title = self._parse_simple(simple.get("title"))
        folding = casing.get("folding") or {}
        self.fold = self._parse_fold(folding.get("default"))
        self.fold_turkic = self._parse_fold(folding.get("turkic"))

        self.special: dict[int, list] = {}
        for entry in casing.get("special") or []:
            self.special.setdefault(_hex(entry["code"]), []).append({
                "language": entry.get("language"),
                "condition": entry.get("condition"),
                "lower": [_hex(t) for t in (entry.get("lower") or [])],
                "title": [_hex(t) for t in (entry.get("title") or [])],
                "upper": [_hex(t) for t in (entry.get("upper") or [])],
            })
        for entries in self.special.values():
            entries.sort(key=lambda e: (
                0 if e["language"] else 1,
                0 if e["condition"] else 1,
                e["language"] or "",
                e["condition"] or "",
            ))

        properties = props.get("properties") or {}
        self.cased_ranges = (properties.get("Cased") or {}).get("True") or []
        self.case_ignorable_ranges = (
            (properties.get("Case_Ignorable") or {}).get("True") or [])
        self.soft_dotted_ranges = (
            (properties.get("Soft_Dotted") or {}).get("True") or [])
        self.ccc_ranges = self._build_ccc(
            properties.get("Canonical_Combining_Class") or {})

    @staticmethod
    def _parse_simple(table) -> dict:
        out = {}
        for source, target in (table or {}).items():
            out[_hex(source)] = _hex(target)
        return out

    @staticmethod
    def _parse_fold(table) -> dict:
        out = {}
        for source, targets in (table or {}).items():
            out[_hex(source)] = tuple(_hex(token) for token in targets)
        return out

    @staticmethod
    def _build_ccc(by_class: dict) -> list:
        """The nonzero combining-class ranges, as a lo-sorted
        [lo, hi, ccc] list (the classes partition the code points)."""
        ranges = []
        for klass, spans in by_class.items():
            value = int(klass)
            if value == 0:
                continue
            for start, stop in spans:
                ranges.append((start, stop, value))
        ranges.sort(key=lambda span: span[0])
        return ranges

    def cased(self, cp: int) -> bool:
        return _in_ranges(self.cased_ranges, cp)

    def case_ignorable(self, cp: int) -> bool:
        return _in_ranges(self.case_ignorable_ranges, cp)

    def soft_dotted(self, cp: int) -> bool:
        return _in_ranges(self.soft_dotted_ranges, cp)

    def ccc(self, cp: int) -> int:
        """The canonical combining class of a code point (0 when
        unlisted)."""
        ranges = self.ccc_ranges
        lo = 0
        hi = len(ranges) - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            start, stop, value = ranges[mid]
            if cp < start:
                hi = mid - 1
            elif cp > stop:
                lo = mid + 1
            else:
                return value
        return 0


def _tables() -> _Tables:
    """The parsed casing tables in this Context (compiled state): built
    from the sealed casing.json and unicode-properties.json artifacts."""
    tables = Context.case_map.get("tables")
    if tables is None:
        tables = _Tables(_cldr.casing(), _cldr.unicode_properties())
        Context.case_map["tables"] = tables
    return tables


def _normalize_type(kind) -> str:
    name = str(kind)
    if name in TYPES:
        return name
    raise ValueError(
        f"unknown case_map type {kind!r} (types: {', '.join(TYPES)})")


def _language_of(locale) -> str | None:
    if locale is None:
        return None
    language = str(locale).replace("_", "-").split("-")[0]
    if not language:
        return None
    return language.lower()


def case_map(text, locale=None, kind="upper") -> str:
    """The locale-aware case mapping of text (rhoella/rhoella#496).

    ``kind`` is ``upper``, ``lower``, ``title`` or ``fold``; an unknown
    kind raises ValueError. ``locale`` is optional: its language subtag
    selects the language-specific SpecialCasing entries (``tr``,
    ``az``, ``lt``); ``None`` or any other locale uses the root
    mappings. No host casing or normalizer is consulted: the sealed
    Unicode 18.0.0 tables are the data."""
    name = _normalize_type(kind)
    source = str(text)
    cps = [ord(ch) for ch in source]
    if not cps:
        return ""
    tables = _tables()
    lang = _language_of(locale)
    if name == "fold":
        out = _fold_cps(tables, cps, lang)
    elif name == "title":
        out = _title_cps(tables, cps, source, lang)
    else:
        out = _map_cps(tables, cps, name, lang)
    return "".join(chr(cp) for cp in out)


def _map_cps(tables: _Tables, cps: list, kind: str, lang) -> list:
    out: list[int] = []
    for index, cp in enumerate(cps):
        out.extend(_map_cp(tables, cp, kind, index, cps, lang))
    return out


def _map_cp(tables: _Tables, cp: int, kind: str, index: int, cps: list,
            lang) -> list:
    """The mapping of one code point in context: the applicable
    SpecialCasing entry (language- and condition-specific entries
    first), else the simple mapping (title falling back to upper), else
    the code point itself."""
    entry = _select_special(tables, cp, kind, index, cps, lang)
    if entry is not None:
        return entry
    mapped = None
    if kind == "upper":
        mapped = tables.simple_upper.get(cp)
    elif kind == "lower":
        mapped = tables.simple_lower.get(cp)
    else:
        mapped = tables.simple_title.get(cp)
        if mapped is None:
            mapped = tables.simple_upper.get(cp)
    return [mapped] if mapped is not None else [cp]


def _select_special(tables: _Tables, cp: int, kind: str, index: int,
                    cps: list, lang):
    """The applicable SpecialCasing mapping list for cp at index, or
    None: the entries whose language is absent or the active language
    and whose condition is absent or holds, most specific first
    (language-tagged before untagged, conditional before plain; then
    language and condition tokens)."""
    entries = tables.special.get(cp)
    if not entries:
        return None
    for entry in entries:
        if entry["language"] and entry["language"] != lang:
            continue
        if entry["condition"] and not _condition_holds(
                tables, entry["condition"], index, cps):
            continue
        return entry[kind]
    return None


def _condition_holds(tables: _Tables, condition: str, index: int,
                     cps: list) -> bool:
    """The SpecialCasing conditions (Unicode Standard §3.13, Default
    Case Algorithms). The scans skip the "removable" characters
    (combining class neither 0 nor 230 for the Lithuanian/Turkic rules;
    case ignorable characters for Final_Sigma)."""
    if condition == "Final_Sigma":
        return _final_sigma(tables, index, cps)
    if condition == "After_Soft_Dotted":
        return _after_soft_dotted(tables, index, cps)
    if condition == "More_Above":
        return _more_above(tables, index, cps)
    if condition == "Before_Dot":
        return _before_dot(tables, index, cps)
    if condition == "After_I":
        return _after_i(tables, index, cps)
    if condition == "Not_Before_Dot":
        return not _before_dot(tables, index, cps)
    return False


def _final_sigma(tables: _Tables, index: int, cps: list) -> bool:
    """Final_Sigma: preceded by a cased letter and zero or more
    case-ignorable characters, and not followed by zero or more
    case-ignorable characters and a cased letter."""
    j = index - 1
    while j >= 0 and tables.case_ignorable(cps[j]):
        j -= 1
    if not (j >= 0 and tables.cased(cps[j])):
        return False
    k = index + 1
    while k < len(cps) and tables.case_ignorable(cps[k]):
        k += 1
    return not (k < len(cps) and tables.cased(cps[k]))


def _previous_anchor(tables: _Tables, index: int, cps: list) -> int:
    """The index of the previous character with combining class 0 or
    230 (the characters between may be removed), or -1."""
    j = index - 1
    while j >= 0:
        klass = tables.ccc(cps[j])
        if klass == 0 or klass == 230:
            break
        j -= 1
    return j


def _next_anchor(tables: _Tables, index: int, cps: list) -> int:
    """The index of the next character with combining class 0 or 230,
    or len(cps)."""
    k = index + 1
    while k < len(cps):
        klass = tables.ccc(cps[k])
        if klass == 0 or klass == 230:
            break
        k += 1
    return k


def _after_soft_dotted(tables: _Tables, index: int, cps: list) -> bool:
    j = _previous_anchor(tables, index, cps)
    return j >= 0 and tables.soft_dotted(cps[j])


def _after_i(tables: _Tables, index: int, cps: list) -> bool:
    j = _previous_anchor(tables, index, cps)
    return j >= 0 and cps[j] == 0x0049


def _more_above(tables: _Tables, index: int, cps: list) -> bool:
    k = _next_anchor(tables, index, cps)
    return k < len(cps) and tables.ccc(cps[k]) == 230


def _before_dot(tables: _Tables, index: int, cps: list) -> bool:
    k = _next_anchor(tables, index, cps)
    return k < len(cps) and cps[k] == 0x0307


def _title_cps(tables: _Tables, cps: list, source: str, lang) -> list:
    """Titlecasing: per word (the engine's UAX #29 word boundaries), the
    first cased code point takes its title mapping (special, else
    simple title, else simple upper) and every other code point in the
    word its lower mapping; context conditions read the original text."""
    from . import segmentation as _segmentation

    out: list[int] = []
    bounds = _segmentation.boundaries("word", source)
    for start, stop in zip(bounds, bounds[1:]):
        first = None
        for index in range(start, stop):
            if first is None and tables.cased(cps[index]):
                first = index
        for index in range(start, stop):
            kind = "title" if index == first else "lower"
            out.extend(_map_cp(tables, cps[index], kind, index, cps, lang))
    return out


def _fold_cps(tables: _Tables, cps: list, lang) -> list:
    """Full case folding (CaseFolding.txt C + F); the Turkic (T)
    entries override for tr/az."""
    turkic = lang in TURKIC
    out: list[int] = []
    for cp in cps:
        mapped = tables.fold_turkic.get(cp) if turkic else None
        if mapped is None:
            mapped = tables.fold.get(cp)
        if mapped is not None:
            out.extend(mapped)
        else:
            out.append(cp)
    return out

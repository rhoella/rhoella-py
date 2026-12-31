"""CLDR plural rules, the compact rule strings — no ICU dependency,
ported from the Ruby reference (reference/ruby/rhoella/plural_rules.rb):
the selector engine resolves [one]/[other]-style variant keys against
the bundle locale.

The rule strings come from the sealed CLDR data package (rhoella.cldr,
the optional rhoella-cldr data), loaded lazily and checksum-verified.
RULES stays as the locale-keyed override table (the pluggability
contract): an entry here wins over the package, so a host can pin or
patch a locale without re-baking; it is tried under the full locale
first, then the language subtag. "other" is implicit (CLDR never lists
a rule for it) and the fallback.

Three TR35 laws (rhoella/rhoella#462, the #455 findings):

  * `n` is the ABSOLUTE value of the source number — a negative number
    selects the same category as its magnitude (en ordinal `-1` → one,
    ar cardinal `-3` → few);
  * the value side of a relation is an integer list: a `a..b` range
    matches only an integer-valued operand in [a, b], while the
    operands stay exact Fractions so `v`/`f`/`t` and the `%` remainder
    match exactly;
  * the table lookup is the full locale through the CLDR subtag ladder
    (the package's own `pt-PT` table wins over `pt`; a region with no
    table falls back to the language, as ICU does).
"""
from __future__ import annotations

import re
from fractions import Fraction

RULES: dict[str, dict[str, str]] = {}

_NUMBER = re.compile(r"\A-?([0-9]+)(?:\.([0-9]+))?\Z")
_RELATION = re.compile(r"\A\s*([niwvftec])\s*(?:%\s*(\d+))?\s*(!?=)\s*(.+?)\s*\Z")
_RANGE = re.compile(r"\A\s*(-?\d+(?:\.\d+)?)\s*\.\.\s*(-?\d+(?:\.\d+)?)\s*\Z")


class PluralRules:
    """The CLDR plural category for a decimal number string in a
    locale, in CLDR canonical evaluation order (zero, one, two, few,
    many — the tables keep each locale's entries in that order); the
    first matching rule wins, "other" otherwise. `type` selects the
    CLDR table: "cardinal" (default) or "ordinal"."""

    @staticmethod
    def category(number, locale: str = "en", type: str = "cardinal") -> str:
        from . import cldr  # local import: cldr → rbnf → plural_rules

        language = PluralRules.language(locale)
        rules = (
            RULES.get(str(locale))
            or RULES.get(language)
            or cldr.plural_rules(locale, type)
        )
        if not rules:
            return "other"

        operands = operands_for(str(number))
        if operands is None:
            return "other"
        for category, rule in rules.items():
            if rule_match(rule, operands):
                return category
        return "other"

    @staticmethod
    def language(locale: str) -> str:
        return re.split(r"[-_]", str(locale), 1)[0]


def operands_for(number: str) -> dict | None:
    """CLDR operands for a decimal string: n (the ABSOLUTE value — the
    sign never enters an operand, TR35), i (integer digits, leading
    zeros stripped), v (visible fraction digit count, trailing zeros
    kept), w (without trailing zeros), f and t (the fraction digits as
    integers, with/without trailing zeros), e = c (the exponent; Fluent
    numbers carry none)."""
    match = _NUMBER.match(number.strip())
    if match is None:
        return None
    int_part = match.group(1)
    frac = match.group(2) or ""
    trimmed = frac.rstrip("0")
    return {
        "n": Fraction(int_part + ("." + frac if frac else "")),
        "i": int(int_part.lstrip("0") or "0"),
        "v": len(frac),
        "w": len(trimmed),
        "f": int(frac) if frac else 0,
        "t": int(trimmed) if trimmed else 0,
        "e": 0,
    }


def rule_match(rule: str | None, operands: dict | None) -> bool:
    """CLDR rule-matching subset: relations joined by and/or; each
    relation is `operand [% int] (=|!=) value`, where the value side
    is a comma-separated list of integers and a..b integer ranges.
    The `@integer`/`@decimal` samples trailing a rule are not part of
    matching and are dropped (the baked rules ship without them)."""
    if operands is None or rule is None or rule.strip() == "":
        return False
    head = rule.split("@")[0]
    return any(
        all(relation_match(relation, operands) for relation in re.split(r"\band\b", disjunction))
        for disjunction in re.split(r"\bor\b", head)
    )


def relation_match(relation: str, operands: dict) -> bool:
    match = _RELATION.match(relation)
    if match is None:
        return False
    value = operands.get(match.group(1), operands.get("e"))
    if match.group(2):
        value = value % int(match.group(2))
    hit = any(
        # TR35 value lists are integers: a range matches an
        # integer-valued operand only (n = 3.5 is outside 3..10).
        bound[0] <= value <= bound[1] and value.denominator == 1
        if isinstance(bound, tuple)
        else value == bound
        for bound in range_list(match.group(4))
    )
    return hit if match.group(3) == "=" else not hit


def range_list(text: str) -> list:
    bounds = []
    for part in text.split(","):
        range = _RANGE.match(part)
        if range:
            bounds.append((Fraction(range.group(1)), Fraction(range.group(2))))
        else:
            bounds.append(Fraction(part.strip()))
    return bounds

"""CLDR plural rules, the compact rule strings — no ICU dependency,
ported from the Ruby reference (reference/ruby/rhoella/plural_rules.rb):
the selector engine resolves [one]/[other]-style variant keys against
the bundle locale.

The rule strings come from the sealed CLDR data package (rhoella.cldr,
the optional rhoella-cldr data), loaded lazily and checksum-verified.
RULES stays as the locale-keyed override table (the pluggability
contract): an entry here wins over the package, so a host can pin or
patch a locale without re-baking. "other" is implicit (CLDR never
lists a rule for it) and the fallback.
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
        rules = RULES.get(language) or cldr.plural_rules(language, type)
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
    """CLDR operands for a decimal string: n (absolute value — the
    reference keeps the sign on `n` verbatim), i (integer digits,
    leading zeros stripped), v (visible fraction digit count, trailing
    zeros kept), w (without trailing zeros), f and t (the fraction
    digits as integers, with/without trailing zeros), e = c (the
    exponent; Fluent numbers carry none)."""
    match = _NUMBER.match(number.strip())
    if match is None:
        return None
    int_part = match.group(1)
    frac = match.group(2) or ""
    trimmed = frac.rstrip("0")
    return {
        "n": Fraction(match.group(0)),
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
    is a comma-separated list of integers, decimals and a..b ranges.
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
        bound[0] <= value <= bound[1] if isinstance(bound, tuple)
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

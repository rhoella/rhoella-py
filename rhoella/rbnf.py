"""CLDR RBNF rule evaluator — the spellout subset the baked rule sets
use (CLDR 49 via unicode-org/cldr-json), ported from the Ruby
reference (reference/ruby/rhoella/rbnf.rb). It implements the LDML
algorithm (TR35, Rule-Based Number Formatting) over integers:

* regular rules keyed by a non-negative base value (the baked key
  string; "11000/1000" expresses base 11000 with radix 1000)
* the special rules "-x" (negative), "x.x"/"0.x"/"x.0" (fraction
  forms; a non-integer input raises — spellout is integer-only here,
  loudly), "Inf"/"NaN" (never selected for integers)
* ``<<`` (the quotient number / divisor) and ``>>`` (the remainder)
  with the ICU divisor = highest power of the radix <= base; ruleset
  references in all four shapes: ``<%%set<``, ``>>%%set>``,
  ``=%%set=``, and ``=#,##0=`` — a decimal FORMAT, rendered with that
  pattern (grouping, half-up; integer magnitudes only)
* ``[optional]`` brackets — included unless the number is an even
  multiple of the divisor; ``[left|right]`` — the TR35 alternative:
  the pipe's right side renders when the left bracket is omitted
* ``$(cardinal,one{…}few{…}other{…})$`` plural substitutions — the
  category of (number / divisor) through rhoella.plural_rules
* multi-variant rule bodies ("a; b; c; fem;gen") render the citation
  variant only — the bake cuts them at the first ';'

Anything outside this subset (fractions, ``<<``/brackets in a negative
rule, bracket nesting, an unknown ruleset reference) raises
UnsupportedRuleError — never silently wrong (the normative-output
law).
"""
from __future__ import annotations

import math
import re

from . import Error
from ._inspect import inspect as _inspect


class UnsupportedRuleError(Error):
    """Raised for rule syntax beyond the documented subset — loud,
    never silently wrong."""


class Decimal:
    """A fractional value for the fraction subset: the sign, the
    integer part and the fraction digits (a string, trailing zeros
    stripped). Integer inputs stay ints."""

    def __init__(self, negative: bool, int_part: int, frac: str):
        self.negative = negative
        self.int_part = int_part
        self.frac_digits = frac

    def abs(self) -> "Decimal":
        if not self.negative:
            return self
        return Decimal(False, self.int_part, self.frac_digits)

    def __abs__(self) -> "Decimal":
        return self.abs()

    def __str__(self) -> str:
        return f"{'-' if self.negative else ''}{self.int_part}.{self.frac_digits}"


def _coerce_number(number):
    """An Integer stays itself; a decimal string (or a finite float,
    via its shortest decimal text) becomes a Decimal when the fraction
    part is nonzero — trailing zeros stripped."""
    if isinstance(number, int) and not isinstance(number, bool):
        return number
    text = None
    if isinstance(number, float):
        if math.isfinite(number):
            text = repr(number)
    elif isinstance(number, str):
        text = number
    match = re.fullmatch(r"(-?)(\d+)(?:\.(\d+))?", text) if text is not None else None
    if not match:
        raise UnsupportedRuleError(f"not a number: {_inspect(number)}")
    int_part = int(match.group(2), 10)
    frac = (match.group(3) or "").rstrip("0")
    if not frac:
        return -int_part if match.group(1) == "-" else int_part
    return Decimal(match.group(1) == "-", int_part, frac)


class Rule:
    """`text` arrives pre-cut at the first ';' (the citation variant).
    The key is the CLDR base value verbatim: a number ("0", "1000"), a
    number/radix pair ("11000/1000"), or a special ("-x", "x.x",
    "Inf", …)."""

    def __init__(self, key: str, text: str):
        self.key = key
        self.text = text
        base, _, radix = key.partition("/")
        self.radix = int(radix, 10) if radix else 10
        self.number = int(base) if re.fullmatch(r"\d+", base) else None
        self._divisor: int | None = None
        self._tokens: list | None = None
        self._substitution_count: int | None = None

    @property
    def numeric(self) -> bool:
        return self.number is not None

    @property
    def negative(self) -> bool:
        return self.key == "-x"

    @property
    def improper_fraction(self) -> bool:
        return self.key == "x.x"

    @property
    def proper_fraction(self) -> bool:
        return self.key == "0.x"

    @property
    def master(self) -> bool:
        return self.key == "x.0"

    @property
    def divisor(self) -> int:
        """The ICU divisor: the highest power of the radix not
        exceeding the base value (the reference's float math verbatim,
        so selection parity holds)."""
        if self.number is None:
            return 1
        if self._divisor is None:
            exp = math.ceil(math.log(self.number) / math.log(self.radix)) \
                if self.number > 0 else 1
            div = self.radix ** exp
            self._divisor = self.radix ** (exp - 1) if div > self.number else div
        return self._divisor

    def even_multiple_of(self, value) -> bool:
        if isinstance(value, Decimal):
            return False
        return value % self.divisor == 0

    @property
    def tokens(self) -> list:
        if self._tokens is None:
            self._tokens = tokenize(self.text)
        return self._tokens

    @property
    def substitution_count(self) -> int:
        if self._substitution_count is None:
            self._substitution_count = _count_substitutions(self.tokens)
        return self._substitution_count


def _count_substitutions(tree: list) -> int:
    count = 0
    for node in tree:
        if node[0] == "sub":
            count += 1
        elif node[0] == "optional":
            count += _count_substitutions(node[1])
            if node[2] is not None:
                count += _count_substitutions(node[2])
    return count


# Tokenizes one rule body: a list of ("text", s) / ("sub", kind, ref)
# nodes, with brackets parsed to ("optional", left, right) (right is
# None without a pipe). The alternatives in the reference regex's
# order (ordered alternation: "=%%set=" before "=#,##0=",
# ">%%set>" before ">>"); searched UNANCHORED from the scan position —
# the span between matches is literal text.
TOKEN = re.compile(
    r"\$\((?P<ptype>cardinal|ordinal),(?P<pcases>[^)]*)\)\$"
    r"|=(?P<eref>%%?[A-Za-z0-9_-]+)="
    r"|=(?P<dec>[0#][0#,.]*)="
    r"|<(?P<lref>%%?[A-Za-z0-9_-]+)<"
    r"|>(?P<rref>%%?[A-Za-z0-9_-]+)>"
    r"|(?P<larrow><<)"
    r"|(?P<rarrow>>{1,3})"
    r"|(?P<open>\[)"
    r"|(?P<close>\])"
    r"|(?P<pipe>\|)"
    r"|(?P<pattern>[0#][0#,.]*)"
)

_PLURAL_CASES = re.compile(r"([A-Za-z]+)\{([^}]*)\}")


def tokenize(text: str) -> list:
    stack = [[]]
    branches: list[list] = []
    pos = 0
    while (match := TOKEN.search(text, pos)):
        if match.start() > pos:
            stack[-1].append(("text", text[pos:match.start()]))
        pos = match.end()
        _emit(match, stack, branches)
    if pos < len(text):
        stack[-1].append(("text", text[pos:]))
    if branches:
        raise UnsupportedRuleError(f"unclosed bracket in rbnf rule {_inspect(text)}")
    return stack[0]


def _emit(match: re.Match, stack: list, branches: list) -> None:
    if match.group("open"):
        node = ["optional", [], None]
        branches.append(node)
        stack[-1].append(node)
        stack.append(node[1])
    elif match.group("close"):
        if not branches:
            raise UnsupportedRuleError("unmatched ] in rbnf rule")
        branches.pop()
        stack.pop()
    elif match.group("pipe"):
        if not branches:
            raise UnsupportedRuleError("| outside brackets in rbnf rule")
        node = branches[-1]
        if node[2] is not None:
            raise UnsupportedRuleError("nested | in rbnf rule")
        node[2] = []
        stack.pop()
        stack.append(node[2])
    elif match.group("larrow"):
        stack[-1].append(("sub", "left", None))
    elif match.group("rarrow"):
        stack[-1].append(("sub", "right", None))
    elif match.group("lref"):
        stack[-1].append(("sub", "left", match.group("lref")))
    elif match.group("rref"):
        stack[-1].append(("sub", "right", match.group("rref")))
    elif match.group("eref"):
        stack[-1].append(("sub", "equals", match.group("eref")))
    elif match.group("dec"):
        stack[-1].append(("sub", "decimal", match.group("dec")))
    elif match.group("ptype"):
        cases = dict(_PLURAL_CASES.findall(match.group("pcases")))
        stack[-1].append(("sub", "plural", [match.group("ptype"), cases]))
    elif match.group("pattern"):
        # A bare decimal pattern outside '=' is plaintext (the ICU
        # spellout rules never rely on it; the reference does the
        # same).
        stack[-1].append(("text", match.group("pattern")))


class RuleSet:
    """The rules in CLDR file order: the special rules first, then the
    numeric rules ascending by base (the selection search relies on
    the ascending order; a stable sort keeps duplicate-base pairs)."""

    def __init__(self, name: str, rules_hash: dict):
        self.name = name
        rules = [Rule(key, text) for key, text in rules_hash.items()]
        numerics = sorted((rule for rule in rules if rule.numeric),
                          key=lambda rule: rule.number)
        self.rules = [rule for rule in rules if not rule.numeric] + numerics

    def rule_for(self, value) -> Rule | None:
        """The selection algorithm (LDML: the rule with the highest
        base value not exceeding the number): negative numbers use the
        -x rule; a rule with two substitutions whose base is NOT a
        multiple of its divisor hands an even-multiple number to the
        PREVIOUS rule (the ICU booster-pair rule). Below the lowest
        base, the lowest numeric rule applies."""
        if isinstance(value, Decimal):
            if value.negative:
                negative = self.negative_rule
                if negative is not None:
                    return negative
            if value.int_part == 0:
                proper = self.proper_fraction_rule
                if proper is not None:
                    return proper
            improper = self.improper_fraction_rule
            if improper is not None:
                return improper
            master = self.master_rule
            if master is not None:
                return master
            raise UnsupportedRuleError(
                f"no fraction rule for {value} in {self.name} (x.x, 0.x or x.0)")
        if value < 0:
            negative = self.negative_rule
            if negative is not None:
                return negative
        rule = self._numeric_rule_for(abs(value))
        if rule is None:
            return self._first_numeric_rule
        if (rule.substitution_count == 2
                and not rule.even_multiple_of(rule.number)
                and rule.even_multiple_of(abs(value))):
            return self._previous_rule_for(rule) or rule
        return rule

    @property
    def negative_rule(self) -> Rule | None:
        for rule in self.rules:
            if rule.negative:
                return rule
        return None

    @property
    def improper_fraction_rule(self) -> Rule | None:
        for rule in self.rules:
            if rule.improper_fraction:
                return rule
        return None

    @property
    def proper_fraction_rule(self) -> Rule | None:
        for rule in self.rules:
            if rule.proper_fraction:
                return rule
        return None

    @property
    def master_rule(self) -> Rule | None:
        for rule in self.rules:
            if rule.master:
                return rule
        return None

    def _previous_rule_for(self, rule: Rule) -> Rule | None:
        index = self.rules.index(rule)
        return self.rules[index - 1] if index > 0 else None

    @property
    def _first_numeric_rule(self) -> Rule | None:
        for rule in self.rules:
            if rule.numeric:
                return rule
        return None

    def _numeric_rule_for(self, value: int) -> Rule | None:
        for rule in reversed(self.rules):
            if rule.numeric and rule.number <= value:
                return rule
        return None


class Group:
    """A baked ruleset GROUP ("SpelloutRules"): ruleset names keyed by
    their CLDR name with % prefixes stripped (%% marks private — not
    user-addressable, reachable through references only)."""

    def __init__(self, sets: dict, locale: str):
        self.locale = locale
        self.sets = {key.removeprefix("%").removeprefix("%"): RuleSet(key, rules)
                     for key, rules in sets.items()}

    def format_number(self, number: int, set_name: str) -> str:
        set_ = self.sets.get(set_name.removeprefix("%").removeprefix("%"))
        if set_ is None:
            raise UnsupportedRuleError(
                f"ruleset {_inspect(set_name)} is not in this group")
        number = _coerce_number(number)
        rule = set_.rule_for(number)
        if rule is None:
            raise UnsupportedRuleError(f"no rule for {number} in {set_name}")
        if rule.negative:
            for node in rule.tokens:
                if node[0] == "text":
                    continue
                if node[0] == "sub" and node[1] == "right":
                    continue
                raise UnsupportedRuleError(
                    f"the -x rule of {set_name} uses <<, brackets or =X= "
                    f"— unsupported")
        return self._render(rule.tokens, number, rule, set_, rule.negative)

    def _render(self, nodes: list, number: int, rule: Rule, set_: RuleSet,
                negative: bool) -> str:
        out = []
        for node in nodes:
            if node[0] == "text":
                out.append(node[1])
            elif node[0] == "optional":
                left, right = node[1], node[2]
                if rule.even_multiple_of(abs(number)):
                    if right is not None:
                        out.append(self._render(right, number, rule, set_, negative))
                else:
                    out.append(self._render(left, number, rule, set_, negative))
            else:
                out.append(self._substitution(node, number, rule, set_, negative))
        return "".join(out)

    def _substitution(self, node: tuple, number, rule: Rule,
                      set_: RuleSet, negative: bool) -> str:
        kind, ref = node[1], node[2]
        if isinstance(number, Decimal):
            return self._fraction_substitution(kind, ref, number, rule, set_, negative)
        if kind == "left":
            if negative:
                raise UnsupportedRuleError(
                    "<< is not allowed in a negative rule")
            return self._format_value(abs(number) // rule.divisor, ref, set_)
        if kind == "right":
            # The negative rule substitutes the magnitude; remainders
            # keep the sign otherwise (the reference's semantics).
            magnitude = abs(number) if negative else abs(number) % rule.divisor
            return self._format_value(magnitude, ref, set_)
        if kind == "equals":
            if negative:
                raise UnsupportedRuleError(
                    "=X= is not allowed in a negative rule")
            if ref is not None and ref.startswith("%"):
                return self._format_value(abs(number), ref, set_)
            return _format_decimal(abs(number), ref or "")
        if kind == "decimal":
            return _format_decimal(abs(number), ref or "")
        # plural: the category of (number / divisor) through the
        # package-fed plural rules.
        from .plural_rules import PluralRules  # local import: cycle breaker

        type, cases = ref
        category = PluralRules.category(str(abs(number) // rule.divisor),
                                        self.locale, type)
        return cases.get(category) or cases.get("other") or ""

    def _fraction_substitution(self, kind: str, ref, number: Decimal,
                               rule: Rule, set_: RuleSet, negative: bool) -> str:
        """The fraction-rule substitutions (the rule is x.x, 0.x or
        x.0): << is the integral part; >> the fractional part
        (digit-by-digit by default, or a referenced fraction rule set);
        =pattern= a decimal format; $(...)$ a plural over the value."""
        if kind == "left":
            if negative:
                raise UnsupportedRuleError(
                    "<< is not allowed in a negative rule")
            return self._format_value(number.int_part, ref, set_)
        if kind == "right":
            if negative:
                return self._format_value(number.abs(), ref, set_)
            return self._fraction_right(number, ref, set_)
        if kind == "equals":
            if ref is not None and ref.startswith("%"):
                return self._format_value(number, ref, set_)
            return _format_decimal(number, ref or "")
        if kind == "decimal":
            return _format_decimal(number, ref or "")
        from .plural_rules import PluralRules  # local import: cycle breaker

        type, cases = ref
        category = PluralRules.category(str(number), self.locale, type)
        return cases.get(category) or cases.get("other") or ""

    def _fraction_right(self, number: Decimal, ref: str | None,
                        set_: RuleSet) -> str:
        """The >> of a fraction rule: without a reference, the fraction
        digits one at a time through this ruleset, space-joined (the
        TR35 "four five six"); with >%set>, that set becomes a fraction
        rule set — its rules' base values are candidate denominators."""
        digits = number.frac_digits
        if ref is None:
            return " ".join(
                self._format_value(int(digit, 10), None, set_) for digit in digits)
        target = self.sets.get(ref.removeprefix("%").removeprefix("%"))
        if target is None:
            raise UnsupportedRuleError(
                f"unknown ruleset reference {_inspect(ref)}")
        rule, numerator = _fraction_rule_for(target, digits)
        if rule is None:
            raise UnsupportedRuleError(f"no fraction rule in {_inspect(ref)}")
        return self._render_fraction_rule(rule.tokens, numerator, rule, target)

    def _render_fraction_rule(self, nodes: list, numerator: int, rule: Rule,
                              target: RuleSet) -> str:
        """Render a rule of a fraction rule set: << is the numerator
        (the fraction times the rule's base value), $(...)$ the plural
        over the numerator."""
        out = []
        for node in nodes:
            if node[0] == "text":
                out.append(node[1])
            elif node[0] == "optional":
                left, right = node[1], node[2]
                if rule.even_multiple_of(numerator):
                    if right is not None:
                        out.append(self._render_fraction_rule(
                            right, numerator, rule, target))
                else:
                    out.append(self._render_fraction_rule(
                        left, numerator, rule, target))
            else:
                kind, ref = node[1], node[2]
                if kind in ("left", "right"):
                    out.append(self._format_value(numerator, ref, target))
                elif kind == "equals":
                    if ref is not None and ref.startswith("%"):
                        out.append(self._format_value(numerator, ref, target))
                    else:
                        out.append(_format_decimal(numerator, ref or ""))
                elif kind == "decimal":
                    out.append(_format_decimal(numerator, ref or ""))
                else:
                    from .plural_rules import PluralRules  # local import: cycle breaker

                    type, cases = ref
                    category = PluralRules.category(
                        str(numerator), self.locale, type)
                    out.append(cases.get(category) or cases.get("other") or "")
        return "".join(out)

    def _format_value(self, value: int, ref: str | None,
                      set_: RuleSet) -> str:
        """A substitution target: a referenced ruleset ("%name" → strip
        the prefixes) or the current ruleset."""
        target = None
        if ref is not None:
            target = self.sets.get(ref.removeprefix("%").removeprefix("%"))
            if target is None:
                raise UnsupportedRuleError(
                    f"unknown ruleset reference {_inspect(ref)}")
        rule = (target or set_).rule_for(value)
        if rule is None:
            raise UnsupportedRuleError(f"no rule for {value}")
        return self._render(rule.tokens, value, rule, target or set_,
                            rule.negative)


def _fraction_rule_for(target: RuleSet, digits: str):
    """The ICU fraction-rule-set selection: the rule whose base value
    is the closest denominator for the fraction (the LCM distance
    search); when two consecutive rules share a base value, the second
    serves the numerator != 1 cases ("one third" / "two thirds").
    Returns (winning_rule, numerator)."""
    rules = [rule for rule in target.rules if rule.numeric]
    if not rules:
        return None, 0
    denom = 10 ** len(digits)
    frac_num = int(digits, 10)
    lcm = 1
    for rule in rules:
        lcm = lcm // math.gcd(lcm, rule.number) * rule.number
    numerator = (2 * frac_num * lcm + denom) // (2 * denom)
    best = None
    best_diff = None
    for rule in rules:
        diff = (numerator * rule.number) % lcm
        if lcm - diff < diff:
            diff = lcm - diff
        if best_diff is None or diff < best_diff:
            best = rule
            best_diff = diff
            if diff == 0:
                break
    index = rules.index(best)
    if index + 1 < len(rules) and rules[index + 1].number == best.number:
        if (2 * frac_num * best.number + denom) // (2 * denom) != 1:
            best = rules[index + 1]
    numerator = (2 * frac_num * best.number + denom) // (2 * denom)
    return best, numerator


def _format_decimal(number, pattern: str) -> str:
    """A minimal ICU DecimalFormat pattern ("#,##0", "0", "0.0",
    "#,##0.#"): three-digit grouping; for a Decimal the fraction
    digits are taken left to right up to the pattern's fraction width
    (the 0s are the minimum, 0/# the maximum)."""
    if isinstance(number, Decimal):
        grouped = re.sub(r"(\d)(?=(\d{3})+$)", r"\1,", str(number.int_part))
        if "," not in pattern:
            grouped = grouped.replace(",", "")
        sign = "-" if number.negative else ""
        if "." not in pattern:
            return sign + grouped
        spec = pattern.split(".", 1)[1]
        minimum = spec.count("0")
        maximum = minimum + spec.count("#")
        frac = number.frac_digits[:maximum].ljust(minimum, "0")
        if not frac or (minimum == 0 and set(frac) == {"0"}):
            return sign + grouped
        return f"{sign}{grouped}.{frac}"
    digits = re.sub(r"(\d)(?=(\d{3})+$)", r"\1,", str(abs(number)))
    if "," not in pattern:
        digits = digits.replace(",", "")
    return ("-" if number < 0 else "") + digits

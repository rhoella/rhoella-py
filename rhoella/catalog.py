"""The localization workflow toolkit (rhoella/rhoella#495,
rhoella/rhoella#497): catalog QA (comparing a translation catalog with
its source), catalog diffing (between two versions) and
pseudo-localization.

The analysis runs over the engine's own Fluent parser — parse,
structural comparison, and the plural rules of the target locale for
the plural-arm check. The Python port of the Ruby reference's
``Rhoella::Catalog`` (``reference/ruby/rhoella/catalog.rb``).

Public surfaces (``rhoella``): ``qa_catalog(source_text, target_text,
source_locale=None, target_locale=None)``, ``diff_catalog(old_text,
new_text)`` and ``pseudo_localize(text)``.

Finding and change records are plain dicts with the keys ``code``,
``entry``, ``attribute``, ``detail`` (plus ``side`` on parse-error
findings, ``"source"`` or ``"target"``), in a deterministic order —
documented in the reference's docs/catalog-qa.md and pinned by
fixtures/catalog-workflow-oracle.json.
"""
from __future__ import annotations

from . import cldr as _cldr

# The pseudo-localization accent map (rhoella/rhoella#497): ASCII
# letters → their accented Latin counterpart, one code point for one;
# every other code point is left unchanged.
PSEUDO_MAP = {
    0x61: 0x00E1, 0x62: 0x0180, 0x63: 0x00E7, 0x64: 0x010F,
    0x65: 0x00E9, 0x66: 0x0192, 0x67: 0x011D, 0x68: 0x0125,
    0x69: 0x00ED, 0x6A: 0x0135, 0x6B: 0x0137, 0x6C: 0x013C,
    0x6D: 0x1E3F, 0x6E: 0x00F1, 0x6F: 0x00F3, 0x70: 0x1E55,
    0x71: 0x024B, 0x72: 0x0155, 0x73: 0x015B, 0x74: 0x0165,
    0x75: 0x00FA, 0x76: 0x1E7D, 0x77: 0x0175, 0x78: 0x1E8B,
    0x79: 0x00FD, 0x7A: 0x017A,
    0x41: 0x00C1, 0x42: 0x0243, 0x43: 0x00C7, 0x44: 0x010E,
    0x45: 0x00C9, 0x46: 0x0191, 0x47: 0x011C, 0x48: 0x0124,
    0x49: 0x00CD, 0x4A: 0x0134, 0x4B: 0x0136, 0x4C: 0x013B,
    0x4D: 0x1E3E, 0x4E: 0x00D1, 0x4F: 0x00D3, 0x50: 0x1E54,
    0x51: 0x024A, 0x52: 0x0154, 0x53: 0x015A, 0x54: 0x0164,
    0x55: 0x00DA, 0x56: 0x1E7C, 0x57: 0x0174, 0x58: 0x1E8A,
    0x59: 0x00DD, 0x5A: 0x0179,
}


def pseudo_localize(text) -> str:
    """Map the ASCII letters of text to their accented
    pseudo-localization counterparts (rhoella/rhoella#497); everything
    else — digits, punctuation, placeables, non-ASCII text — is
    unchanged."""
    return "".join(chr(PSEUDO_MAP.get(ord(ch), ord(ch))) for ch in str(text))


def qa_catalog(source_text, target_text, source_locale=None,
               target_locale=None) -> list:
    """Compare an FTL translation catalog with its source
    (rhoella/rhoella#497). Returns the deterministic list of finding
    dicts (keys ``code``, ``entry``, ``attribute``, ``detail``,
    ``side``) — see the reference's docs/catalog-qa.md for the finding
    codes and the order."""
    source = _parse_catalog(source_text)
    target = _parse_catalog(target_text)
    required = _required_plural_categories(target_locale)
    findings: list = []

    def add(code, entry=None, attribute=None, detail="", side=None):
        findings.append({
            "code": code, "entry": entry, "attribute": attribute,
            "detail": str(detail), "side": side,
        })

    # Phase 1 — the parser diagnostics of both sides, source then target.
    for side, catalog in (("source", source), ("target", target)):
        for diagnostic in catalog["diagnostics"]:
            add("parse-error", None, None, diagnostic["message"], side)

    # Phase 2 — every source entry, in source order.
    for ident in source["order"]:
        src = source["by_id"][ident]
        tgt = target["by_id"].get(ident)
        if tgt is None:
            add("missing-message", ident)
            continue
        src_attrs = list(src.attributes.keys())
        tgt_attrs = list(tgt.attributes.keys())
        for name in src_attrs:
            if name not in tgt_attrs:
                add("missing-attribute", ident, name)
        for name in tgt_attrs:
            if name not in src_attrs:
                add("extra-attribute", ident, name)
        term = ident.startswith("-")
        if src.pattern is not None and tgt.pattern is not None:
            _qa_part(add, ident, None, src.pattern, tgt.pattern, term)
        for name in src_attrs:
            if name in tgt_attrs:
                _qa_part(add, ident, name, src.attributes[name],
                         tgt.attributes[name], term)

    # Phase 3 — every target entry, in target order: entries the source
    # lacks, then the plural-arm coverage of its NUMBER selects.
    for ident in target["order"]:
        tgt = target["by_id"][ident]
        if ident not in source["by_id"]:
            add("extra-message", ident)
        if not required:
            continue
        for attribute, elements in _target_parts(tgt):
            for arms in _plural_selects(elements):
                for category in sorted(set(required) - set(arms)):
                    add("missing-plural-arm", ident, attribute, category)

    return findings


def diff_catalog(old_text, new_text) -> list:
    """The deterministic change list between two FTL catalog versions
    (rhoella/rhoella#497; keys ``code``, ``entry``, ``attribute``,
    ``detail``)."""
    old = _parse_catalog(old_text)
    new_catalog = _parse_catalog(new_text)
    changes: list = []

    def add(code, entry, attribute=None, detail=""):
        changes.append({
            "code": code, "entry": entry, "attribute": attribute,
            "detail": str(detail),
        })

    for ident in old["order"]:
        o = old["by_id"][ident]
        n = new_catalog["by_id"].get(ident)
        if n is None:
            add("removed", ident)
        else:
            _diff_entry(add, o, n, ident)
    for ident in new_catalog["order"]:
        if ident not in old["by_id"]:
            add("added", ident)
    return changes


# --- parsing helpers ---------------------------------------------------------

def _parse_catalog(text) -> dict:
    """Parse one FTL catalog: the entries in source order (first
    definition of an id wins), and the parser diagnostics."""
    from . import parse as _parse
    from .cst import cst_diagnostics

    source = str(text)
    messages = _parse(source)
    by_id: dict = {}
    order: list = []
    for message in messages:
        if message.id in by_id:
            continue
        by_id[message.id] = message
        order.append(message.id)
    diagnostics = cst_diagnostics(source)
    return {"by_id": by_id, "order": order, "diagnostics": diagnostics}


def _required_plural_categories(locale):
    """The required plural categories of a locale: the CLDR cardinal
    categories of the sealed plural rules plus "other"; None when the
    package carries no rules for the locale (the check is skipped)."""
    if locale is None:
        return None
    rules = _cldr.plural_rules(locale)
    if not rules:
        return None
    return list(rules.keys()) + ["other"]


def _target_parts(message) -> list:
    """The (attribute, elements) parts of a message: the value (None
    attribute) when present, then each attribute."""
    parts = []
    if message.pattern is not None:
        parts.append((None, message.pattern))
    for name, elements in message.attributes.items():
        parts.append((name, elements))
    return parts


def _plural_selects(elements) -> list:
    """The arm-key lists of the NUMBER selects inside elements, in
    element-walk order."""
    out = []
    for element in _each_element(elements):
        if element[0] == "select" and _number_selector(element[1]):
            out.append([arm[0] for arm in element[2]])
    return out


def _number_selector(selector) -> bool:
    return (isinstance(selector, (list, tuple)) and len(selector) >= 2
            and selector[0] == "func_ref" and selector[1] == "NUMBER")


def _each_element(elements):
    """Yields every element of the tree (selectors, arms, call
    arguments) in depth-first order."""
    if not isinstance(elements, (list, tuple)):
        return
    for element in elements:
        if not isinstance(element, (list, tuple)):
            continue
        yield element
        tag = element[0]
        if tag == "select":
            yield from _each_element([element[1]])
            for _key, arm in element[2]:
                yield from _each_element(arm)
            yield from _each_element(element[3])
        elif tag == "term_ref":
            yield from _each_element_from_args(element[2])
        elif tag == "term_attr":
            yield from _each_element_from_args(element[3])
        elif tag == "func_ref":
            yield from _each_element_from_args(element[2])


def _each_element_from_args(args):
    if not isinstance(args, dict):
        return
    for value in args.get("positional") or []:
        yield from _each_element([value])
    for value in (args.get("named") or {}).values():
        yield from _each_element([value])


def _normalized(elements) -> list:
    """The normalized structural form of an element list — adjacency and
    literal spans folded away — for equality comparisons."""
    out = []
    for element in elements:
        if not isinstance(element, (list, tuple)):
            continue
        out.append(_normalize_element(element))
    return out


def _normalize_element(element) -> list:
    tag = element[0]
    if tag == "text":
        return ["text", element[1]]
    if tag == "units":
        return ["units", element[1]]
    if tag == "var":
        return ["var", element[1]]
    if tag == "message_ref":
        return ["message_ref", element[1]]
    if tag == "message_attr":
        return ["message_attr", element[1], element[2]]
    if tag == "term_ref":
        return ["term_ref", element[1], _normalize_args(element[2])]
    if tag == "term_attr":
        return ["term_attr", element[1], element[2],
                _normalize_args(element[3])]
    if tag == "func_ref":
        return ["func_ref", element[1], _normalize_args(element[2])]
    if tag == "select":
        return ["select", _normalize_element(element[1]),
                [[key, _normalized(arm)] for key, arm in element[2]],
                _normalized(element[3])]
    return [str(element[0]), str(element[1])]


def _normalize_args(args):
    if not isinstance(args, dict):
        return None
    named = args.get("named") or {}
    return [_normalized(args.get("positional") or []),
            [[name, _normalized([named[name]])] for name in sorted(named)]]


def _variables(elements) -> list:
    """The sorted distinct variable names in elements."""
    return sorted({element[1] for element in _each_element(elements)
                   if element[0] == "var"})


def _terms(elements) -> list:
    """The sorted distinct term references in elements."""
    return sorted({element[1] for element in _each_element(elements)
                   if element[0] in ("term_ref", "term_attr")})


def _plural_arm_keys(elements) -> list:
    """The sorted distinct arm keys of the NUMBER selects in elements."""
    return sorted({key for arms in _plural_selects(elements) for key in arms})


# --- qa part comparison ------------------------------------------------------

def _qa_part(add, entry, attribute, source_elements, target_elements, term):
    if not term:
        if _normalized(source_elements) == _normalized(target_elements):
            add("identical-to-source", entry, attribute)
    source_vars = _variables(source_elements)
    target_vars = _variables(target_elements)
    for name in sorted(set(source_vars) - set(target_vars)):
        add("missing-variable", entry, attribute, name)
    for name in sorted(set(target_vars) - set(source_vars)):
        add("extra-variable", entry, attribute, name)
    source_terms = _terms(source_elements)
    target_terms = _terms(target_elements)
    for name in sorted(set(source_terms) - set(target_terms)):
        add("missing-term", entry, attribute, name)
    for name in sorted(set(target_terms) - set(source_terms)):
        add("extra-term", entry, attribute, name)


# --- diff part comparison ----------------------------------------------------

def _diff_entry(add, old, new_catalog, ident):
    # The value part (attribute None): present↔absent or content differs.
    old_value = old.pattern
    new_value = new_catalog.pattern
    if old_value is not None or new_value is not None:
        changed = (old_value is None or new_value is None
                   or _normalized(old_value) != _normalized(new_value))
        if changed:
            add("changed-value", ident)
        if old_value is not None and new_value is not None:
            _diff_part(add, ident, None, old_value, new_value)
    old_attrs = old.attributes
    new_attrs = new_catalog.attributes
    for name in sorted(set(old_attrs.keys()) | set(new_attrs.keys())):
        if name not in new_attrs:
            add("removed-attribute", ident, name)
        elif name not in old_attrs:
            add("added-attribute", ident, name)
        else:
            if _normalized(old_attrs[name]) != _normalized(new_attrs[name]):
                add("changed-attribute", ident, name)
            _diff_part(add, ident, name, old_attrs[name], new_attrs[name])


def _diff_part(add, entry, attribute, old_elements, new_elements):
    old_vars = _variables(old_elements)
    new_vars = _variables(new_elements)
    for name in sorted(set(old_vars) - set(new_vars)):
        add("variable-removed", entry, attribute, name)
    for name in sorted(set(new_vars) - set(old_vars)):
        add("variable-added", entry, attribute, name)
    old_terms = _terms(old_elements)
    new_terms = _terms(new_elements)
    for name in sorted(set(old_terms) - set(new_terms)):
        add("term-removed", entry, attribute, name)
    for name in sorted(set(new_terms) - set(old_terms)):
        add("term-added", entry, attribute, name)
    old_arms = _plural_arm_keys(old_elements)
    new_arms = _plural_arm_keys(new_elements)
    for key in sorted(set(old_arms) - set(new_arms)):
        add("arm-removed", entry, attribute, key)
    for key in sorted(set(new_arms) - set(old_arms)):
        add("arm-added", entry, attribute, key)

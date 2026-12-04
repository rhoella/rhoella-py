"""The sealed CLDR data package loader, ported from the Ruby reference
(reference/ruby/rhoella/cldr.rb): compact JSON artifacts baked offline
from unicode-org/cldr-json at the release pinned in manifest.json (CLDR
49 as shipped — the rhoella/rhoella tools/bake_cldr.rb pipeline). The
DATA is not bundled with rhoella: it lives in the optional rhoella-cldr
package, discovered per runtime, or any directory the host supplies
(load_cldr_data / the RHOELLA_CLDR_DATA variable). Without it the
locale functions raise CldrError naming the install — loud, never
silently wrong.

Every read is lazy and checksum-verified against the manifest seal
(sha256 per artifact, computed over the raw bytes); a corrupted or
stale artifact raises CldrError instead of serving wrong locale data
(the normative-output law). No side effects at import: the first load
happens on first use; artifacts are parsed once and served shared.
"""
from __future__ import annotations

import hashlib
import json
import os
from typing import Any, Callable

from . import Error

LIST_TYPES = {"and": "standard", "or": "or", "unit": "unit"}

NO_DATA_MESSAGE = (
    "no CLDR data available — install the rhoella-cldr package "
    "(pip install rhoella-cldr) or point the loader at a package "
    "directory with load_cldr_data() / RHOELLA_CLDR_DATA"
)


class CldrError(Error):
    """Raised by the sealed CLDR package when it cannot serve a request
    (no data installed, a locale or ruleset the package does not carry,
    a checksum mismatch against the manifest seal)."""


Reader = Callable[[str], str]

_reader: Reader | None = None
_manifest: dict | None = None
_artifacts: dict[str, Any] = {}
_calendar_locales: list[str] | None = None
_list_locales: list[str] | None = None
_rbnf_locales: list[str] | None = None
_unit_locales_cache: list[str] | None = None


def _file_reader(root: str) -> Reader:
    def read(path: str) -> str:
        with open(os.path.join(root, path), encoding="utf-8") as handle:
            return handle.read()
    return read


def _package_reader() -> Reader | None:
    """The installed rhoella-cldr package's data (importlib.resources),
    or None when it is not installed. The traversable resolves eagerly
    — a missing module must surface here, not inside the reader."""
    try:
        from importlib.resources import files
        root = files("rhoella_cldr")
    except (ImportError, ModuleNotFoundError, FileNotFoundError, TypeError):
        return None

    def read(path: str) -> str:
        return (root / path).read_text(encoding="utf-8")
    return read


def _resolve_reader() -> Reader:
    """The discovery order: the explicit path (load_cldr_data), the
    RHOELLA_CLDR_DATA environment variable, the installed rhoella-cldr
    package."""
    if _reader is not None:
        return _reader
    env = os.environ.get("RHOELLA_CLDR_DATA")
    if env:
        return _file_reader(env)
    package = _package_reader()
    if package is not None:
        return package
    raise CldrError(NO_DATA_MESSAGE)


def load_cldr_data(path: str | os.PathLike) -> None:
    """Point the loader at an explicit rhoella-cldr data directory and
    verify the seal eagerly (checksums over every artifact)."""
    set_cldr_data(_file_reader(os.fspath(path)))
    verify()


def set_cldr_data(reader: Reader | None) -> None:
    """Supply (or detach) the raw data source. Resets all caches: the
    next read re-verifies the seal."""
    global _reader, _manifest, _calendar_locales, _list_locales, _rbnf_locales
    global _unit_locales_cache
    _reader = reader
    _manifest = None
    _artifacts.clear()
    _calendar_locales = None
    _list_locales = None
    _rbnf_locales = None
    _unit_locales_cache = None


def clear_cldr_data() -> None:
    """Detach the data source: the locale functions raise CldrError
    until a new source is supplied (the core Fluent functions are
    unaffected)."""
    set_cldr_data(None)


def _load_artifact(path: str) -> Any:
    if path in _artifacts:
        return _artifacts[path]
    read = _resolve_reader()
    entry = manifest()["artifacts"].get(path)
    if entry is None:
        raise CldrError(f"artifact {path!r} is not in the package manifest")
    content = read(path)
    actual = hashlib.sha256(content.encode("utf-8")).hexdigest()
    if actual != entry["sha256"]:
        raise CldrError(
            f"checksum mismatch for {path!r}: expected {entry['sha256']}, "
            f"got {actual} — the sealed package was modified; restore it "
            f"from the rhoella-cldr release")
    parsed = json.loads(content)
    _artifacts[path] = parsed
    return parsed


def manifest() -> dict:
    global _manifest
    if _manifest is None:
        _manifest = json.loads(_resolve_reader()("manifest.json"))
    return _manifest


def release() -> str:
    """The pinned CLDR release the package was baked from."""
    return manifest()["cldr_release"]


def locales() -> list:
    """The locale set the package carries."""
    return manifest()["locales"]


def plural_rules(locale: str, type: str = "cardinal") -> dict | None:
    """The plural rule table for a locale ({"one": "i = 1 and v = 0",
    …} in CLDR evaluation order), cardinal by default; None when the
    locale is not in the package (the caller falls back to "other")."""
    table = _load_artifact("plural-rules.json").get(type)
    if not table:
        return None
    return table.get(_resolve(locale, list(table.keys())))


def calendar_symbols(locale: str) -> dict | None:
    """The gregorian calendar symbol tables for a locale (months, days,
    dayPeriods — wide/abbreviated contexts, CLDR keys)."""
    key = _resolve(locale, calendar_locales())
    if not key:
        return None
    return _load_artifact(f"calendars/{key}.json")["gregorian"]


def list_patterns() -> dict:
    """The baked listPattern tables ({locale => {"types" => …}}) — the
    catalog-addressable data surface behind list()."""
    return _load_artifact("list-patterns.json")["locales"]


def number_symbols(locale: str) -> dict | None:
    """The number-symbol record for a locale (rhoella-cldr#1): the
    decimal/group/plus/minus/percent signs, minimumGroupingDigits and
    the decimal pattern — the per-locale symbol set number formatting
    needs (the plurimath surface). None for locales the package lacks
    (the fallback law, like plurals)."""
    records = _load_artifact("number-symbols.json")["locales"]
    key = _resolve(locale, list(records.keys()))
    return None if key is None else records[key]


DISPLAY_KINDS = {
    "language": "languages", "languages": "languages",
    "script": "scripts", "scripts": "scripts",
    "territory": "territories", "territories": "territories",
}


def display_name(code: str, locale: str = "en-US",
                 kind: str = "language") -> str | None:
    """The display name for a code (language, script or territory) in a
    locale (rhoella#39): display_name("de", "fr") → "allemand". None for
    a code or locale the package lacks — the locale-function fallback
    law; an unknown kind raises the named error."""
    table = DISPLAY_KINDS.get(kind)
    if table is None:
        raise CldrError(
            f"unknown display-name kind {kind!r} (language, script, territory)")
    keys = _artifact_locale_keys("display-names")
    key = _resolve(locale, keys)
    if key is None:
        return None
    entries = _load_artifact(f"display-names/{key}.json").get(table) or {}
    return entries.get(code)


UNIT_FORMS = ("long", "short", "narrow")


def _unit_form(form: str) -> str:
    key = str(form)
    if key not in UNIT_FORMS:
        raise CldrError(f"unknown unit form {key!r}")
    return key


def _unit_locales() -> list:
    global _unit_locales_cache
    if _unit_locales_cache is None:
        _unit_locales_cache = [key for key in _artifact_locale_keys("units")
                               if key != "manifest"]
    return _unit_locales_cache


def _unit_record(unit: str, locale: str, form: str) -> dict | None:
    form_key = _unit_form(form)
    key = _resolve(locale, _unit_locales())
    if key is None:
        return None
    forms = _load_artifact(f"units/{key}.json").get("forms") or {}
    record = (forms.get(form_key) or {}).get(unit)
    if record is None:
        raise CldrError(
            f"the package carries no unit {unit!r} "
            f"(form {form_key!r}, locale {key!r})")
    return record


def unit_name(unit: str, locale: str = "en-US",
              form: str = "long") -> str | None:
    """The unit display name for a CLDR unit id in a locale and form
    (rhoella#40): unit_name("length-kilometer", "fr") → "kilomètres".
    form is "long" (default) / "short" / "narrow". A unit missing its
    display name raises CldrError — never an English fallback; None for
    locales the package lacks."""
    record = _unit_record(unit, locale, form)
    if record is None:
        return None
    name = record.get("displayName")
    if not isinstance(name, str):
        raise CldrError(f"no display name for unit {unit!r} (form {form!r})")
    return name


def unit_pattern(unit: str, count=1, locale: str = "en-US",
                 form: str = "long") -> str | None:
    """The pluralized unit pattern for a count (rhoella#40): the pattern
    with the {0} placeholder, keyed by the count's CLDR plural
    category. A unit the package does not carry raises CldrError —
    never an English fallback; None for locales the package lacks."""
    from .plural_rules import PluralRules  # local import: cldr → rbnf → plural_rules

    record = _unit_record(unit, locale, form)
    if record is None:
        return None
    patterns = record.get("patterns") or {}
    category = PluralRules.category(count, locale)
    pattern = patterns.get(category) or patterns.get("other")
    if pattern is None:
        raise CldrError(
            f"no unit pattern for unit {unit!r} "
            f"(category {category!r}, form {form!r})")
    return pattern


def unit_compound_pattern(kind: str, locale: str = "en-US",
                          form: str = "long") -> str | None:
    """The compound unit pattern for a form (rhoella#40): kind is "per",
    "times", "power2" or "power3". A kind the form lacks raises
    CldrError; None for locales the package lacks."""
    form_key = _unit_form(form)
    key = _resolve(locale, _unit_locales())
    if key is None:
        return None
    compound = (_load_artifact(f"units/{key}.json").get("compound") or {}).get(form_key) or {}
    pattern = compound.get(kind)
    if pattern is None:
        raise CldrError(
            f"no compound unit pattern {kind!r} "
            f"(available: {', '.join(compound)})")
    return pattern


def _grouping_sizes(pattern: str) -> dict:
    runs = [sum(1 for char in run if char in "#0") for run in pattern.split(".")[0].split(",")]
    secondary = runs[-2] if len(runs) > 1 and runs[-2] > 1 else None
    return {"primary": runs[-1] if runs else None, "secondary": secondary}


def number_format(locale: str) -> dict | None:
    """The number config for a locale (rhoella#35 — the one number surface
    the engine keeps; numbers render in plurimath): the record above with
    the decimal pattern under "patterns" and the grouping sizes read off
    it — primary is the rightmost group, secondary the one before it when
    it is a fixed size ("#,##,##0.###" → 3 / 2; "#,##0.###" → 3 / None) —
    and minimumGroupingDigits as an int. None for locales the package
    lacks."""
    record = number_symbols(locale)
    if record is None:
        return None
    pattern = record.get("decimal_pattern")
    config = {key: value for key, value in record.items() if key != "decimal_pattern"}
    config["minimum_grouping_digits"] = int(record.get("minimum_grouping_digits", 0))
    config["patterns"] = {"decimal": pattern}
    config["grouping"] = _grouping_sizes(pattern or "")
    return config


def list(items, locale: str = "en-US", conj: str = "and",
         style: str = "standard") -> str:
    """Join already-localized items with the locale's listPattern
    (start/middle/end/"2" composition). Locales or types the package
    lacks fall back to the bare ", " join — the same fallback law as
    plurals."""
    if style != "standard":
        raise CldrError(f"unknown list style {style!r}")
    type = LIST_TYPES.get(conj)
    if type is None:
        raise CldrError(f"unknown list conjunction {conj!r}")
    key = _resolve(locale, list_locales())
    patterns = None
    if key is not None:
        patterns = list_patterns().get(key, {}).get("types", {}).get(type)
    if not patterns:
        return ", ".join(str(item) for item in items)
    return _compose_list([str(item) for item in items], patterns)


def spellout(number: int, locale: str = "en-US",
             ruleset: str = "spellout-cardinal") -> str:
    """Spell a number with the locale's RBNF rules. `ruleset` accepts
    the surface names ("spellout-cardinal" — the locale's citation
    cardinal as resolved into the artifact's roles) or an explicit
    ruleset name from the baked groups."""
    return _format_rbnf(number, locale, ruleset, "cardinal")


def ordinal(number: int, locale: str = "en-US",
            ruleset: str = "spellout-ordinal") -> str:
    """The ordinal surface; the artifact's ordinal role is the locale's
    citation ordinal (masculine where CLDR genders them)."""
    return _format_rbnf(number, locale, ruleset, "ordinal")


def rbnf(locale: str) -> dict | None:
    """The raw rbnf artifact for a locale: roles + the full
    SpelloutRules/OrdinalRules groups."""
    key = _resolve(locale, rbnf_locales())
    if not key:
        return None
    return _load_artifact(f"rbnf/{key}.json")


def verify() -> bool:
    """Verify every artifact in the seal (CI gate — no network, no
    re-bake; also exercised on every load)."""
    for path in manifest()["artifacts"]:
        _load_artifact(path)
    return True


def calendar_locales() -> list:
    global _calendar_locales
    if _calendar_locales is None:
        _calendar_locales = _artifact_locale_keys("calendars")
    return _calendar_locales


def list_locales() -> list:
    global _list_locales
    if _list_locales is None:
        _list_locales = [*list_patterns().keys()]
    return _list_locales


def rbnf_locales() -> list:
    global _rbnf_locales
    if _rbnf_locales is None:
        _rbnf_locales = _artifact_locale_keys("rbnf")
    return _rbnf_locales


def _artifact_locale_keys(kind: str) -> list:
    prefix = kind + "/"
    keys = []
    for path in manifest()["artifacts"]:
        if path.startswith(prefix) and path.endswith(".json"):
            keys.append(path[len(prefix):-len(".json")])
    return keys


def _resolve(locale: str, available: list) -> str | None:
    """Locale resolution: exact key first, then subtags stripped from
    the right ("en-US" → "en"; "zh-Hant-TW" → "zh-Hant" → "zh")."""
    parts = str(locale).replace("_", "-").split("-")
    while parts:
        candidate = "-".join(parts)
        if candidate in available:
            return candidate
        parts.pop()
    return None


def _compose_list(items: list, patterns: dict) -> str:
    """ListPattern composition (CLDR): two items use the "2" pair
    (falling back to start); more items nest end, then middle, with
    start at the head."""
    if len(items) == 0:
        return ""
    if len(items) == 1:
        return items[0]
    return _build_list_level(items, patterns, "2" if len(items) == 2 else "end")


def _build_list_level(items: list, patterns: dict, level: str) -> str:
    if len(items) == 2:
        return _format_pair(items[0], items[1],
                            patterns.get(level) or patterns["start"])
    head = _build_list_level(items[:-1], patterns,
                             "start" if len(items) == 3 else "middle")
    return _format_pair(head, items[-1],
                        patterns.get(level) or patterns["middle"])


def _format_pair(first: str, second: str, pattern: str) -> str:
    return pattern.replace("{0}", first).replace("{1}", second)


def _format_rbnf(number: int, locale: str, ruleset: str,
                 role: str) -> str:
    """RBNF rendering through the baked rules: the surface names map to
    the artifact's roles ("SpelloutRules/spellout-cardinal" paths —
    the bake resolved the citation ruleset per locale); any other
    name is looked up explicitly across OrdinalRules then
    SpelloutRules by CLDR name (leading % prefixes stripped)."""
    from .rbnf import Group  # local import: rbnf → plural_rules → cldr

    data = rbnf(locale)
    if data is None:
        raise CldrError(_no_locale_message(locale, "rbnf"))
    path = _roles_and_groups(data, ruleset, role)
    group_name, set_name = path.split("/", 1)
    group = Group(data[group_name], locale)
    return group.format_number(number, set_name)


def _roles_and_groups(data: dict, ruleset: str, role: str) -> str:
    roles = data["roles"]
    if ruleset == f"spellout-{role}" and roles.get(role):
        return roles[role]
    for group_name in ("OrdinalRules", "SpelloutRules"):
        for key in data.get(group_name, {}).keys():
            if key.removeprefix("%").removeprefix("%") == ruleset:
                return f"{group_name}/{key}"
    raise CldrError(
        f"ruleset {ruleset!r} not found for this locale (roles: {roles!r})")


def _no_locale_message(locale: str, kind: str) -> str:
    return (
        f"no baked {kind} data for locale {locale!r} (package carries: "
        f"{', '.join(locales())}; extend LOCALES in tools/bake_cldr.rb "
        f"and re-bake)"
    )

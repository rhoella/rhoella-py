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
import re
from typing import Any, Callable

from . import Error
from ._inspect import inspect as _inspect
from .context import Context
from .data import Data

LIST_TYPES = {"and": "standard", "or": "or", "unit": "unit"}

# The calendar ids the package bakes (rhoella/rhoella#169): gregorian
# plus the sixteen non-gregorian CLDR calendars.
CALENDARS = [
    "gregorian", "buddhist", "chinese", "coptic", "dangi", "ethiopic",
    "ethiopic-amete-alem", "hebrew", "indian", "islamic", "islamic-civil",
    "islamic-rgsa", "islamic-tbla", "islamic-umalqura", "japanese",
    "persian", "roc",
]

# The time-zone name widths and kinds the package bakes (rhoella/rhoella#184).
TIME_ZONE_WIDTHS = ("long", "short")
TIME_ZONE_KINDS = ("generic", "standard", "daylight")

# The unit preference categories the package bakes (rhoella/rhoella#202).
UNIT_PREFERENCE_CATEGORIES = (
    "area", "concentration", "consumption", "duration", "energy", "force",
    "length", "mass", "mass-density", "power", "pressure", "speed",
    "temperature", "volume", "year-duration",
)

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

# The read-only data (reader, manifest, artifacts, derived locale
# indexes) lives in the Data layer (./data.py); the state compiled FROM
# it (the RBNF rule groups) lives in the Context layer
# (./context.py). Per-call state never lives at module level.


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
        # The data package resolves its own layout (the wheels ship the
        # sealed package under data/) — its PATH export is the
        # authoritative anchor.
        from pathlib import Path as _Path

        from rhoella_cldr import PATH as packaged_path
        resolved = packaged_path() if callable(packaged_path) else packaged_path
        root = _Path(str(resolved))
    except (ImportError, ModuleNotFoundError, FileNotFoundError, TypeError):
        return None

    def read(path: str) -> str:
        return (root / path).read_text(encoding="utf-8")
    return read


def _resolve_reader() -> Reader:
    """The discovery order: the explicit path (load_cldr_data), the
    RHOELLA_CLDR_DATA environment variable, the installed rhoella-cldr
    package."""
    if Data.reader is not None:
        return Data.reader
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
    try:
        from . import _native
        _native.set_cldr_data_dir(os.fspath(path))
        import sys
        package = sys.modules.get(__name__.split(".")[0])
        if package is not None:
            package._NATIVE_READY = True
    except ImportError:
        pass


def set_cldr_data(reader: Reader | None) -> None:
    """Supply (or detach) the raw data source. Resets BOTH layers — the
    read-only data (the manifest, the artifacts, the locale indexes) and
    the state compiled from it (the RBNF rule groups): the next read
    re-verifies the seal."""
    Data.reset()
    Context.reset()
    Data.reader = reader


def clear_cldr_data() -> None:
    """Detach the data source: the locale functions raise CldrError
    until a new source is supplied (the core Fluent functions are
    unaffected)."""
    set_cldr_data(None)


def _load_artifact(path: str) -> Any:
    if path in Data.artifacts:
        return Data.artifacts[path]
    read = _resolve_reader()
    entry = manifest()["artifacts"].get(path)
    if entry is None:
        raise CldrError(f"artifact {_inspect(path)} is not in the package manifest")
    content = read(path)
    actual = hashlib.sha256(content.encode("utf-8")).hexdigest()
    if actual != entry["sha256"]:
        raise CldrError(
            f"checksum mismatch for {_inspect(path)}: expected {entry['sha256']}, "
            f"got {actual} — the sealed package was modified; restore it "
            f"from the rhoella-cldr release")
    parsed = json.loads(content)
    Data.artifacts[path] = parsed
    return parsed


def manifest() -> dict:
    if Data.manifest is None:
        Data.manifest = json.loads(_resolve_reader()("manifest.json"))
    return Data.manifest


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
    return table.get(_resolve(locale, tuple(table.keys())))


def plural_range(start, end, locale: str = "en-US") -> str:
    """The CLDR plural category for a range (rhoella/rhoella#187): the
    TR35 plural-ranges table maps a <start, end> plural-category pair to
    the category of the range. Each of start/end is a number (the
    category derives through the plural rules) or a category name; a
    pair the table omits — or a locale the table does not carry — falls
    to the TR35 default: the end category. Never None; an unknown
    category name raises CldrError."""
    start_category = _count_category(start, locale)
    end_category = _count_category(end, locale)
    table = _load_artifact("plural-ranges.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    record = table.get(key) if key else None
    if record is None:
        return end_category
    return record.get(f"{start_category}+{end_category}", end_category)


def week_data(locale: str = "en-US") -> dict | None:
    """The week vocabulary for a locale (rhoella/rhoella#190): the
    resolved weekData record — region, first_day, min_days,
    weekend_start, weekend_end and week_of_preference — from the global
    week-data.json map through the locale ladder. None for a locale the
    package lacks."""
    table = _load_artifact("week-data.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    return table.get(key) if key else None


def measurement_data(locale: str = "en-US") -> dict | None:
    """The measurement vocabulary for a locale (rhoella/rhoella#212): the
    territory-resolved measurementData record — region, measurement_system
    (metric/US/UK), temperature_system (the temperature-category override
    where CLDR gives one) and paper_size (A4/US-Letter) — from the global
    measurement-data.json map through the locale ladder. None for a locale
    the package lacks."""
    table = _load_artifact("measurement-data.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    return table.get(key) if key else None


def locale_layout(locale: str = "en-US") -> dict | None:
    """The locale layout facts (rhoella/rhoella#259): character_order
    (left-to-right / right-to-left) and line_order (top-to-bottom),
    through the locale ladder. None for a locale the package lacks."""
    table = _load_artifact("layout.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    return table.get(key) if key else None


def context_transforms(locale: str = "en-US") -> dict | None:
    """The context transforms for a locale (rhoella/rhoella#256): the
    usage -> context -> transform map. The locales whose ladder declares
    none take {}; None for a locale the package lacks."""
    table = _load_artifact("context-transforms.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    return table.get(key) if key else None


def context_transform(locale: str, usage: str, context: str) -> str | None:
    """One context transform (rhoella/rhoella#256): the transform for a
    usage in a context ("stand_alone" / "ui_list_or_menu"). None when
    the locale, usage or context has no entry."""
    transforms = context_transforms(locale)
    if not transforms:
        return None
    return transforms.get(usage, {}).get(context)


def character_labels(locale: str = "en-US") -> dict | None:
    """The character labels for a locale (rhoella/rhoella#257): the
    {"labels", "patterns"} record. None for a locale the package lacks."""
    table = _load_artifact("character-labels.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    return table.get(key) if key else None


def character_label(locale: str, key: str) -> str | None:
    """One character label (rhoella/rhoella#257); None unknown key."""
    labels = character_labels(locale)
    if not labels:
        return None
    return labels.get("labels", {}).get(key)


def character_label_pattern(locale: str, key: str) -> str | None:
    """One character-label pattern (rhoella/rhoella#257); None unknown."""
    labels = character_labels(locale)
    if not labels:
        return None
    return labels.get("patterns", {}).get(key)


def typographic_names(locale: str = "en-US") -> dict | None:
    """The typographic names for a locale (rhoella/rhoella#258): the
    axis_names / style_names / feature_names record. None unknown."""
    table = _load_artifact("typographic-names.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    return table.get(key) if key else None


def typographic_name(locale: str, code: str) -> str | None:
    """One typographic name (rhoella/rhoella#258): an axis, style or
    feature code. None for an unknown code or locale."""
    names = typographic_names(locale)
    if not names:
        return None
    for section in ("axis_names", "style_names", "feature_names"):
        value = names.get(section, {}).get(code)
        if value is not None:
            return value
    return None


def exemplar_characters(locale: str = "en-US") -> dict | None:
    """The exemplar character sets for a locale (rhoella/rhoella#255):
    the characters record. None for a locale the package lacks."""
    table = _load_artifact("exemplar-characters.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    return table.get(key) if key else None


def compact_decimal_formats(locale: str = "en-US") -> dict | None:
    """The compact decimal patterns for a locale (rhoella/rhoella#254):
    the short/long magnitude maps — {style: {magnitude: {count: pattern}}}.
    None for a locale the package lacks."""
    table = _load_artifact("compact-decimals.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    return table.get(key) if key else None


def compact_decimal_pattern(locale: str, magnitude, count: str = "other",
                            style: str = "short") -> str | None:
    """One compact decimal pattern (rhoella/rhoella#254): the pattern for
    a magnitude, a count key (a plural category or CLDR's literal "1"
    exception) and a style. The count falls back to other; None for an
    unknown style, magnitude or locale."""
    formats = compact_decimal_formats(locale)
    if not formats:
        return None
    table = formats.get(style)
    if not table:
        return None
    entry = table.get(str(magnitude))
    if not entry:
        return None
    return entry.get(count) or entry.get("other")


def currency_spacing(locale: str = "en-US") -> dict | None:
    """The currency spacing rules for a locale (rhoella/rhoella#260): the
    before_currency / after_currency records. None for a locale the
    package lacks."""
    table = _load_artifact("currency-spacing.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    return table.get(key) if key else None


def number_symbols_for(locale: str, numbering_system: str = "latn") -> dict | None:
    """The per-numbering-system symbol record for a locale
    (rhoella/rhoella#262). None for an unknown system or locale."""
    table = _load_artifact("numbering-system-symbols.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    record = table.get(key) if key else None
    return record.get(numbering_system) if record else None


def rg_scope() -> list:
    """The CLDR regional-grouping scope table (rhoella/rhoella#261): the
    ordered rgPath declarations from the CLDR supplemental rgScope.xml
    (an XML-only supplemental, not projected into cldr-json)."""
    return _load_artifact("rg-scope.json")["paths"]


def canonical_locale(locale: str = "en-US") -> str:
    """The canonicalized locale id (rhoella/rhoella#215): TR35 Annex C —
    the syntax canonicalization, the BCP47 legacy-rule replacement, the
    ordered Alias Rules loop (iw -> he, sh -> sr-Latn, en-UK -> en-GB, ...)
    and the Territory Exception (a multi-replacement territory resolves
    via the language's likely territory, else the first). The plain
    language-script-region-variants id; extensions are out of scope."""
    artifact = _load_artifact("locale-aliases.json")
    raw = str(locale).replace("_", "-")
    legacy = artifact.get("legacy", {})
    hit = legacy.get(raw.lower())
    if hit is not None:
        return hit
    fields = _canonical_fields(raw)
    if fields is None:
        return raw
    likely = _load_artifact("likely-subtags.json")["likely_subtags"]
    for _ in range(20):
        rule = next(
            (r for r in artifact["rules"] if _alias_rule_matches(r, fields)),
            None)
        if rule is None:
            break
        _alias_apply_rule(rule, fields, likely)
    return _canonical_id(fields)


def _alias_script_subtag(part: str) -> bool:
    return len(part) == 4 and part.isascii() and part.isalpha()


def _alias_region_subtag(part: str) -> bool:
    return ((len(part) == 2 and part.isascii() and part.isalpha()) or
            (len(part) == 3 and part.isascii() and part.isdigit()))


def _canonical_fields(locale_id: str):
    if not locale_id:
        return None
    parts = locale_id.split("-")
    fields = {"l": [], "s": [], "r": [], "v": []}
    index = 0
    if parts[0].lower() == "root":
        fields["l"].append(parts[0])
        index = 1
    elif _alias_script_subtag(parts[0]):
        index = 0
    else:
        fields["l"].append(parts[0].lower())
        index = 1
    for part in parts[index:]:
        if not fields["s"] and _alias_script_subtag(part):
            fields["s"].append(part[0].upper() + part[1:].lower())
        elif not fields["r"] and _alias_region_subtag(part):
            fields["r"].append(part.upper())
        else:
            fields["v"].append(part.lower())
    fields["v"] = sorted(set(fields["v"]))
    if fields["l"] == ["und"]:
        fields["l"] = []
    return fields


def _alias_rule_matches(rule: dict, fields: dict) -> bool:
    return all(set(rule["type"][field]) <= set(fields[field])
               for field in ("l", "s", "r", "v"))


def _alias_apply_rule(rule: dict, fields: dict, likely: dict) -> None:
    type_ = rule["type"]
    repl = rule["repl"]
    for field in ("l", "s", "v"):
        type_values = type_[field]
        repl_values = repl[field]
        if type_values:
            nxt = [value for value in fields[field] if value not in type_values]
            for item in repl_values:
                if item not in nxt:
                    nxt.append(item)
            fields[field] = nxt
        elif not fields[field] and repl_values:
            fields[field] = repl_values[:]
    type_regions = type_["r"]
    repl_regions = repl["r"]
    if type_regions:
        candidates = [value for value in fields["r"]
                      if value not in type_regions]
        for item in repl_regions:
            if item not in candidates:
                candidates.append(item)
    elif not fields["r"] and repl_regions:
        candidates = repl_regions[:]
    else:
        candidates = fields["r"][:]
    if len(candidates) > 1:
        candidates = [_alias_territory_exception(candidates, fields, likely)]
    fields["r"] = candidates


def _alias_territory_exception(candidates: list, fields: dict,
                               likely: dict) -> str:
    language = fields["l"][0] if fields["l"] else None
    if language is None:
        return candidates[0]
    script = fields["s"][0] if fields["s"] else None
    key = f"{language}-{script}" if script else language
    resolved = likely.get(key) or likely.get(language)
    if resolved:
        parts = resolved.split("-")
        if len(parts) > 2 and parts[2] in candidates:
            return parts[2]
    return candidates[0]


def _canonical_id(fields: dict) -> str:
    parts = [fields["l"][0] if fields["l"] else "und"]
    if fields["s"]:
        parts.append(fields["s"][0])
    if fields["r"]:
        parts.append(fields["r"][0])
    parts.extend(sorted(fields["v"]))
    return "-".join(parts)


def numbering_system(code: str) -> dict | None:
    """The numbering-system registry record for a code (rhoella/rhoella#218):
    {"type": "numeric", "digits": ...} for the numeric systems or
    {"type": "algorithmic", "rules": ...} for the algorithmic ones — from
    the global numbering-systems.json registry. None for an unknown code."""
    return _load_artifact("numbering-systems.json")["systems"].get(str(code))


def numbering_systems() -> dict:
    """The whole numbering-system registry (rhoella/rhoella#218): the 97
    CLDR systems keyed by code (78 numeric, 19 algorithmic)."""
    return _load_artifact("numbering-systems.json")["systems"]


def default_numbering_system(locale: str = "en-US") -> str | None:
    """The locale's default numbering system (rhoella/rhoella#218): the
    defaultNumberingSystem id (bn -> beng, my -> mymr, ar -> latn) through
    the locale ladder. None for a locale the package lacks."""
    table = _load_artifact("numbering-systems.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    record = table.get(key) if key else None
    return record["default_numbering_system"] if record else None


def other_numbering_systems(locale: str = "en-US") -> dict | None:
    """The locale's alternative numbering systems (rhoella/rhoella#218):
    the otherNumberingSystems map (native / traditional / finance — zh ->
    {"native": "hanidec", "traditional": "hans", "finance": "hansfin"})
    through the locale ladder. None for a locale the package lacks."""
    table = _load_artifact("numbering-systems.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    record = table.get(key) if key else None
    return record["other_numbering_systems"] if record else None


def territory_containment(code: str) -> dict | None:
    """The territory containment record for a code (rhoella/rhoella#221):
    the container record — contains, the grouping / deprecated status
    child lists and is_grouping on the six grouping containers (003, 202,
    419, EU, EZ, UN) — from the global territory-containment.json map.
    None for a code that is not a container."""
    return _load_artifact("territory-containment.json")["containers"].get(str(code))


def territory_contains(code: str) -> list | None:
    """The codes a territory container contains (rhoella/rhoella#221):
    the record's contains list — 001 -> 019 002 150 142 009. None for a
    code that is not a container."""
    record = territory_containment(code)
    return record["contains"] if record else None


def territory_containers(code: str) -> list:
    """The containers a territory code is contained in (rhoella/rhoella#221):
    the inverse of the containment map — US -> 021, UN; 005 -> 019, 419.
    Sorted; empty for a code no container carries."""
    containers = _load_artifact("territory-containment.json")["containers"]
    code = str(code)
    return sorted(key for key, record in containers.items() if code in record["contains"])


def windows_zone(windows_id: str, territory: str = "001") -> list | None:
    """The Windows time zone mapping for a Windows zone id
    (rhoella/rhoella#224): the IANA time zone ids for the territory — the
    territory's entry when present, else the 001 default. None for an
    unknown Windows zone name."""
    records = _load_artifact("windows-zones.json")["zones"].get(str(windows_id))
    if records is None:
        return None
    entry = records.get(str(territory))
    return entry if entry is not None else records["001"]


def windows_zones() -> dict:
    """The whole Windows time zone mapping registry (rhoella/rhoella#224):
    Windows zone name -> {territory -> [IANA ids]} over the 142 zones."""
    return _load_artifact("windows-zones.json")["zones"]


def windows_zone_name(iana_id: str) -> str | None:
    """The Windows zone name of an IANA time zone id (rhoella/rhoella#224):
    the reverse of the mapping — America/New_York -> Eastern Standard
    Time. None for an unknown IANA id."""
    iana_id = str(iana_id)
    for windows_id, records in _load_artifact("windows-zones.json")["zones"].items():
        for ids in records.values():
            if iana_id in ids:
                return windows_id
    return None


def subdivision_contains(code: str) -> list | None:
    """The subdivision containment record for a code (rhoella/rhoella#227):
    the container code's contained subdivision codes — GB -> gbeng gbnir
    gbsct gbwls; aznx -> azbab ... None for an unknown code."""
    return _load_artifact("subdivision-containment.json")["containers"].get(str(code))


def subdivision_container(code: str) -> str | None:
    """The container of a subdivision code (rhoella/rhoella#227): the
    reverse of the containment map — usak -> US; azbab -> aznx. None for an
    unknown subdivision code."""
    code = str(code)
    for container, subdivisions in _load_artifact("subdivision-containment.json")["containers"].items():
        if code in subdivisions:
            return container
    return None


def subdivision_containment() -> dict:
    """The whole subdivision containment registry (rhoella/rhoella#227):
    container code -> [subdivision codes] over the 413 containers."""
    return _load_artifact("subdivision-containment.json")["containers"]


def character_fallback(code: str) -> list | None:
    """The character fallback record for a code point (rhoella/rhoella#230):
    the ordered substitute strings for a U+XXXX code point — U+00AD -> ["-"];
    U+2015 -> ["—", "-"]; U+00A9 -> ["(C)"]. None for an unknown code
    point."""
    return _load_artifact("character-fallbacks.json")["fallbacks"].get(str(code))


def character_fallbacks() -> dict:
    """The whole character fallback registry (rhoella/rhoella#230): the
    169 code points -> ordered substitute strings."""
    return _load_artifact("character-fallbacks.json")["fallbacks"]


def language_matching() -> dict:
    """The language-matching data record (rhoella/rhoella#233): the whole
    baked language-matching resource — paradigm_locales, match_variables,
    match_variable_regions and the 381 language_match rules in table
    order."""
    return _load_artifact("language-matching.json")


def language_match_distance(desired: str, supported: str) -> int:
    """The language-matching distance (rhoella/rhoella#233): TR35's
    matching distance (MD) between a desired and a supported locale over
    the written language-matching table — both locales maximized (Likely
    Subtags; und is not maximized), then per differing subtag in
    {language, script, region} the first matching rule's distance (`*`
    wildcards; the $variables expanded over the territory containment;
    oneway rules in the desired -> supported direction only). An int."""
    data = _load_artifact("language-matching.json")
    likely = _load_artifact("likely-subtags.json")["likely_subtags"]
    desired_fields = _language_match_fields(str(desired), likely)
    supported_fields = _language_match_fields(str(supported), likely)
    distance = 0
    for level in range(3):
        if desired_fields[level] == supported_fields[level]:
            continue
        for candidate in data["language_match"]:
            if candidate["desired"].count("-") != level:
                continue
            if _language_match_rule_matches(candidate, desired_fields,
                                            supported_fields, data):
                distance += candidate["distance"]
                break
    return distance


def _language_match_fields(locale: str, likely: dict):
    language, script, region = _parse_locale_id(locale)
    if language != "und":
        maximum = _maximize_locale_in(likely, locale)
        if maximum is not None:
            return _parse_locale_id(maximum)
    return language, script, region


def _language_match_rule_matches(rule: dict, desired_fields, supported_fields,
                                 data: dict) -> bool:
    desired_pattern = rule["desired"].split("-")
    supported_pattern = rule["supported"].split("-")
    if (_language_match_pattern(desired_pattern, desired_fields, data) and
            _language_match_pattern(supported_pattern, supported_fields, data)):
        return True
    if rule.get("oneway"):
        return False
    return (_language_match_pattern(desired_pattern, supported_fields, data) and
            _language_match_pattern(supported_pattern, desired_fields, data))


def _language_match_pattern(pattern: list, fields, data: dict) -> bool:
    for index, part in enumerate(pattern):
        value = fields[index] if index < len(fields) else None
        if not _language_match_field(part, value, data):
            return False
    return True


def _language_match_field(part: str, value, data: dict) -> bool:
    if part == "*":
        return True
    if part.startswith("$!"):
        regions = data["match_variable_regions"].get("$" + part[2:], [])
        return value not in regions
    if part.startswith("$"):
        regions = data["match_variable_regions"].get(part, [])
        return value in regions
    return part == value


def grammatical_data() -> dict:
    """The grammatical-features data record (rhoella/rhoella#236): the whole
    baked grammatical-features resource — the 61 nominal-target locale
    records, the three derivation records (und, de, fr) and the 55-locale
    person-list gender policy."""
    return _load_artifact("grammatical-features.json")


def grammatical_features(locale: str = "en-US") -> dict | None:
    """The nominal grammatical-feature record for a locale
    (rhoella/rhoella#236): the grammatical features the language's
    nominals inflect — grammatical_case / grammatical_gender /
    grammatical_definiteness value lists, the units scope restricted
    lists under units — through the locale ladder. None for a locale the
    package does not carry; {} for the twelve featureless locales."""
    table = _load_artifact("grammatical-features.json")["locales"]
    key = _resolve(locale, table.keys())
    return table.get(key) if key is not None else None


def grammatical_derivations(locale: str = "en-US") -> dict:
    """The grammatical derivation rules for a locale (rhoella/rhoella#236):
    derive_compound / derive_component — the locale's own record where
    CLDR carries one (de, fr), else the root und record."""
    table = _load_artifact("grammatical-features.json")["derivations"]
    key = _resolve(locale, table.keys())
    if key is not None:
        return table[key]
    return table["und"]


def person_list_gender(locale: str = "en-US") -> str | None:
    """The person-list gender policy for a locale (rhoella/rhoella#236):
    neutral / mixedNeutral / maleTaints, through the locale ladder
    (zh-Hant included). None for a locale the table does not carry."""
    table = _load_artifact("grammatical-features.json")["person_list_gender"]
    key = _resolve(locale, table.keys())
    return table.get(key) if key is not None else None


def emoji_annotation(emoji: str, locale: str = "en-US") -> dict | None:
    """The emoji annotation record for one emoji (rhoella/rhoella#239):
    {"default": [keywords...], "tts": [name]} — the locale's own
    annotation map first, then its parent subtag maps (en-AU -> en);
    None when no candidate carries the key."""
    code = str(emoji)
    locales = [key for key in _artifact_locale_keys("annotations") if key != "manifest"]
    parts = str(locale).replace("_", "-").split("-")
    while parts:
        candidate = "-".join(parts)
        if candidate in locales:
            table = _load_artifact(f"annotations/{candidate}.json")["annotations"]
            if code in table:
                return table[code]
        parts.pop()
    return None


def emoji_annotations(locale: str = "en-US") -> dict | None:
    """The emoji annotation map for a locale (rhoella/rhoella#239): the
    locale's own annotations/<locale>.json map through the subtag ladder
    — the 78 baked CLDR annotation locales (some partial override maps).
    None for a locale the package lacks."""
    locales = [key for key in _artifact_locale_keys("annotations") if key != "manifest"]
    key = _resolve(locale, locales)
    if key is None:
        return None
    return _load_artifact(f"annotations/{key}.json")["annotations"]


def bcp47_keywords() -> dict:
    """The whole BCP 47 extension keyword registry (rhoella/rhoella#242):
    the u and t extension tables (29 u keys, 8 t keys, 1,080 values)."""
    return _load_artifact("bcp47-keywords.json")["keywords"]


def bcp47_keyword(key: str) -> dict | None:
    """The BCP 47 keyword record for a key (rhoella/rhoella#242): the
    {description, alias?, value_type?, values} record; the key is looked
    up across the u then t extension tables. None for an unknown key."""
    keywords = _load_artifact("bcp47-keywords.json")["keywords"]
    code = str(key)
    for extension in ("u", "t"):
        table = keywords.get(extension, {})
        if code in table:
            return table[code]
    return None


def subdivision_alias(code: str) -> dict | None:
    """The subdivision alias record for a code (rhoella/rhoella#242):
    {replacement, reason}; None for an unknown code."""
    table = _load_artifact("subdivision-zone-aliases.json")["subdivision_aliases"]
    return table.get(str(code))


def zone_alias(zone_id: str) -> dict | None:
    """The time zone alias record for a zone id (rhoella/rhoella#242):
    {replacement, reason}; None for an unknown zone."""
    table = _load_artifact("subdivision-zone-aliases.json")["zone_aliases"]
    return table.get(str(zone_id))


def _person_name_locales() -> list:
    return [key for key in _artifact_locale_keys("person-names") if key != "manifest"]


def person_names(locale: str = "en-US") -> dict | None:
    """The person-names record for a locale (rhoella/rhoella#245): the
    personNames record through the subtag ladder. None for a locale the
    package lacks."""
    key = _resolve(locale, _person_name_locales())
    if key is None:
        return None
    return _load_artifact(f"person-names/{key}.json")["person_names"]


def person_name_order(locale: str = "en-US") -> str | None:
    """The locale's default name order (rhoella/rhoella#245):
    "surnameFirst" when the record's surnameFirst list carries the
    locale's language, else "givenFirst". None for a locale the package
    lacks."""
    key = _resolve(locale, _person_name_locales())
    if key is None:
        return None
    record = _load_artifact(f"person-names/{key}.json")["person_names"]
    language = key.split("-")[0]
    surname_first = record.get("surnameFirst") or []
    return "surnameFirst" if language in surname_first else "givenFirst"


def person_name_pattern(locale: str = "en-US", order: str | None = None,
                        length: str | None = None, usage: str | None = None,
                        formality: str | None = None) -> str | None:
    """One person-name pattern (rhoella/rhoella#245): the pattern string
    from the personName graph (order x length x usage x formality).
    Defaults: order = person_name_order(locale), length and formality =
    the record's defaults, usage = "referring"."""
    key = _resolve(locale, _person_name_locales())
    if key is None:
        return None
    record = _load_artifact(f"person-names/{key}.json")["person_names"]
    language = key.split("-")[0]
    surname_first = (record.get("surnameFirst") or [])
    chosen_order = order if order is not None else \
        ("surnameFirst" if language in surname_first else "givenFirst")
    chosen_length = length if length is not None else record.get("length")
    chosen_usage = usage if usage is not None else "referring"
    chosen_formality = formality if formality is not None else record.get("formality")
    node = record.get("personName")
    for part in (chosen_order, chosen_length, chosen_usage, chosen_formality):
        if not isinstance(node, dict):
            return None
        node = node.get(part)
    return node if isinstance(node, str) else None


def locale_keywords(locale: str = "en-US") -> dict | None:
    """The Unicode locale extension (-u-) keywords of a locale id
    (rhoella/rhoella#248): the keyword map — de-u-co-phonebk ->
    {"co": "phonebk"}, en-US-u-ca-gregory-nu-latn -> {"ca": "gregory",
    "nu": "latn"} — with a valueless key mapping to True and multi-subtag
    values joined with "-". None when the locale carries no -u-
    extension."""
    parts = str(locale).replace("_", "-").split("-")
    start = None
    for index in range(1, len(parts)):
        if len(parts[index]) == 1:
            start = index
            break
    if start is None or parts[start].lower() != "u":
        return None
    keywords = {}
    key = None
    value = None
    for part in parts[start + 1:]:
        if len(part) == 1:
            break
        if len(part) == 2:
            if key is not None:
                keywords[key] = value if value is not None else True
            key = part
            value = None
        elif key is not None:
            value = part if value is None else f"{value}-{part}"
    if key is not None:
        keywords[key] = value if value is not None else True
    return keywords


def segmentations(locale: str = "en-US") -> dict | None:
    """The segmentation metadata for a locale (rhoella/rhoella#249): the
    break-type records through the subtag ladder. None for a locale the
    package lacks."""
    table = _load_artifact("segmentations.json")["locales"]
    key = _resolve(locale, table.keys())
    return table.get(key) if key is not None else None


def sentence_suppressions(locale: str = "en-US") -> list | None:
    """The SentenceBreak suppression list for a locale
    (rhoella/rhoella#249): the abbreviations that do not end a sentence,
    through the subtag ladder. None when absent / unknown."""
    record = segmentations(locale)
    if not isinstance(record, dict):
        return None
    sentence = record.get("SentenceBreak")
    if not isinstance(sentence, dict):
        return None
    return sentence.get("standard")


def segmentation_rules() -> dict:
    """The CLDR segmentation rule chains (rhoella/rhoella#442): the baked
    segmentation-rules.json artifact — the root rulesets (grapheme, word,
    sentence, line: variables and ordered rules in CLDR source order) and
    the per-locale override sections. The Segmentation engine compiles
    it."""
    return _load_artifact("segmentation-rules.json")


def unicode_properties() -> dict:
    """The Unicode property tables the segmentation rules match on
    (rhoella/rhoella#442): the baked unicode-properties.json artifact
    (UCD 18.0.0: the 18 properties as sorted [lo, hi] ranges with their
    alias tables)."""
    return _load_artifact("unicode-properties.json")


def transforms() -> dict:
    """The CLDR transform rules (rhoella/rhoella#445): the baked
    transforms.json artifact — all 380 transforms with their verbatim
    tRule text, metadata and the alias index. The Transforms engine
    compiles it."""
    return _load_artifact("transforms.json")


def unit_conversion() -> dict:
    """The CLDR unit conversion tables (rhoella/rhoella#445): the baked
    unit-conversion.json artifact — prefixes, constants, quantities,
    convertUnit factors and offsets, the unit-id components and the
    unit/usage aliases. The UnitConversion engine reads it."""
    return _load_artifact("unit-conversion.json")


def normalization() -> dict:
    """The Unicode 18.0.0 normalization compatibility data (rhoella/rhoella#470,
    rhoella-cldr 0.2.57): the baked normalization.json artifact — the
    compatibility_decompositions (UCD UnicodeData.txt field-5 entries,
    raw one-step "U+XXXX" → [targets]) and the composition_exclusions
    (the 1,120 Full_Composition_Exclusion code points). The normalization
    engine reads it for NFKC/NFKD and the composition exclusions."""
    return _load_artifact("normalization.json")


def casing() -> dict:
    """The Unicode 18.0.0 case mapping data (rhoella/rhoella#495, #496;
    rhoella-cldr 0.2.58): the baked casing.json artifact — the simple
    upper/lower/title maps from UnicodeData.txt, the unconditional and
    conditional (language-tagged) SpecialCasing.txt entries, and the
    full (C+F) and Turkic (T) CaseFolding.txt maps. The case-mapping
    engine reads it so every path cases text from the same pinned UCD
    18.0.0 tables."""
    return _load_artifact("casing.json")


# --- the CLDR supplementary register (rhoella/rhoella#495, #498;
# rhoella-cldr 0.2.58) -----------------------------------------------
#
# Six plain code lookups over the sealed supplement artifacts: the
# canonical CLDR code (a script code like "Latn", a territory like
# "DE", a calendar id like "gregorian", a language group like "gem")
# or None — no ladder, no fallback.

def _code(value) -> str:
    return "" if value is None else str(value)


def script_metadata(script) -> dict | None:
    """The CLDR script metadata record for a script code (``Latn``):
    rank, age, sample_char, id_usage, rtl, lb_letters, has_case,
    shaping_req, ime, density, origin_country, likely_language."""
    return _load_artifact("script-metadata.json")["scripts"].get(_code(script))


def territory_info(territory) -> dict | None:
    """The CLDR territory info record for a territory code (``DE``):
    population, gdp, literacy_percent and the per-language records
    (population_percent, official_status, writing_percent,
    literacy_percent)."""
    return _load_artifact("territory-info.json")["territories"].get(
        _code(territory))


def primary_zone(territory) -> str | None:
    """The primary IANA time zone of a territory (``DE`` →
    ``Europe/Berlin``) — only the territories CLDR names carry one;
    None otherwise."""
    return _load_artifact("primary-zones.json")["zones"].get(_code(territory))


def calendar_data(calendar) -> dict | None:
    """The CLDR calendar data record for a calendar id (``gregorian``):
    calendar_system, inherit_eras and the eras array (code, start, end,
    aliases)."""
    return _load_artifact("calendar-data.json")["calendars"].get(
        _code(calendar))


def code_mappings(code) -> dict | None:
    """The CLDR code mappings record for a territory or currency code
    (``AD`` → {alpha3, numeric, fips10}, ``ALL`` → {numeric})."""
    return _load_artifact("code-mappings.json")["mappings"].get(_code(code))


def language_group(group) -> list | None:
    """The member codes of a CLDR language group (``gem`` → the sorted
    member languages and nested subgroup ids), or None."""
    return _load_artifact("language-groups.json")["groups"].get(_code(group))


def language_groups(language) -> list | None:
    """The CLDR language groups a language code belongs to (``en`` →
    ``["gmw"]``), or None for a code no group lists."""
    return _load_artifact("language-groups.json")["by_language"].get(
        _code(language))


def unit_gender(unit: str, locale: str = "en-US", form: str = "long") -> str | None:
    """The unit's grammatical gender (rhoella/rhoella#250)."""
    entry = _unit_entry(unit, locale, form)
    if entry is None:
        return None
    return entry.get("gender")


def unit_grammatical_pattern(unit: str, count, locale: str = "en-US",
                             form: str = "long",
                             grammatical_case: str = "") -> str | None:
    """The case-qualified unit pattern (rhoella/rhoella#250): the pattern
    for a grammatical case and count from the entry's grammatical map; the
    "other" category is the fallback. None when the locale/unit carries no
    such case pattern."""
    entry = _unit_entry(unit, locale, form)
    if entry is None:
        return None
    grammatical = entry.get("grammatical") or {}
    table = grammatical.get(str(grammatical_case))
    if not isinstance(table, dict):
        return None
    category = _count_category(count, locale)
    return table.get(category) or table.get("other")


def _annotation_derived_locales() -> list:
    return [key for key in _artifact_locale_keys("annotations-derived") if key != "manifest"]


def emoji_derived_annotation(emoji: str, locale: str = "en-US") -> dict | None:
    """The derived emoji annotation record for one emoji
    (rhoella/rhoella#251) with the per-key ladder fallback."""
    code = str(emoji)
    locales = _annotation_derived_locales()
    parts = str(locale).replace("_", "-").split("-")
    while parts:
        candidate = "-".join(parts)
        if candidate in locales:
            table = _load_artifact(f"annotations-derived/{candidate}.json")["annotations"]
            if code in table:
                return table[code]
        parts.pop()
    return None


def emoji_derived_annotations(locale: str = "en-US") -> dict | None:
    """The derived emoji annotation map for a locale
    (rhoella/rhoella#251) through the subtag ladder."""
    key = _resolve(locale, _annotation_derived_locales())
    if key is None:
        return None
    return _load_artifact(f"annotations-derived/{key}.json")["annotations"]


def currency_fraction(code: str) -> dict:
    """The currency fraction metadata for a code (rhoella/rhoella#193):
    the resolved record — digits, rounding, cash_digits, cash_rounding —
    from the global currency-fractions.json table. A code the table does
    not list falls to the default record (the TR35 default rule); never
    None."""
    artifact = _load_artifact("currency-fractions.json")
    return artifact["fractions"].get(code) or artifact["default"]


def calendar_preference(locale: str = "en-US") -> list | None:
    """The calendar preference list for a locale (rhoella/rhoella#196):
    the territory's ordered list of commonly used CLDR calendars (region
    resolution: explicit region subtag -> likelySubtags region -> 001),
    through the locale ladder. None for a locale the package lacks."""
    table = _load_artifact("calendar-preferences.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    return table.get(key) if key else None


def time_data(locale: str = "en-US") -> dict | None:
    """The hour-cycle preference record for a locale (rhoella/rhoella#196):
    {"preferred": "h", "allowed": ["h", "hb", "H", "hB"]} — the hour cycle
    the 'j' skeleton symbol selects and the allowed tokens in preference
    order. None for a locale the package lacks."""
    table = _load_artifact("time-data.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    return table.get(key) if key else None


def day_period_rules(locale: str = "en-US") -> dict | None:
    """The day-period rule tables for a locale (rhoella/rhoella#199): the
    {"format": {...}, "selection": {...}} record from the global
    day-period-rules.json map through the locale ladder. None for a
    locale the package lacks."""
    table = _load_artifact("day-period-rules.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    return table.get(key) if key else None


def day_period(time: str, locale: str = "en-US", type: str = "format") -> str:
    """The day period for a time of day (rhoella/rhoella#199): a "HH:MM"
    24-hour time (00:00-23:59) mapped through the locale's rule table —
    the fixed at points first (noon, midnight), then the covering
    from/before interval (midnight-spanning allowed); a locale with no
    rule table (or an unknown locale) takes the TR35 fallback: am before
    12:00, pm from 12:00. `type` selects the format (default) or
    selection table."""
    kind = str(type)
    if kind not in ("format", "selection"):
        raise CldrError(
            f"unknown day period rule type {_inspect(kind)} (format, selection)")
    minutes = _day_period_minutes(str(time))
    rules = day_period_rules(locale)
    table = rules.get(kind) if rules else None
    if not table:
        return "am" if minutes < 720 else "pm"
    for name, rule in table.items():
        if "at" in rule and _day_period_minutes(rule["at"]) == minutes:
            return name
    for name, rule in table.items():
        if "from" not in rule:
            continue
        start = _day_period_minutes(rule["from"])
        before = _day_period_minutes(rule["before"], allow_24=True)
        hit = (start <= minutes < before if before > start else
               minutes >= start or minutes < before)
        if hit:
            return name
    return "am" if minutes < 720 else "pm"


def _day_period_minutes(time: str, allow_24: bool = False) -> int:
    match = re.fullmatch(r"([0-9]{2}):([0-9]{2})", time)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2))
        if minute <= 59 and (hour <= 23 or (allow_24 and hour == 24 and minute == 0)):
            return hour * 60 + minute
    raise CldrError(f"invalid time {_inspect(time)} (HH:MM, 00:00-23:59)")


def unit_preferences(locale: str = "en-US") -> dict | None:
    """The territory unit preference record for a locale
    (rhoella/rhoella#202): category -> usage -> ranked unit list, from the
    global unit-preferences.json map through the locale ladder. None for
    a locale the package lacks."""
    table = _load_artifact("unit-preferences.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    return table.get(key) if key else None


def unit_preference(category: str, locale: str = "en-US",
                    usage: str = "default") -> list | None:
    """The ranked unit list for a category and usage (rhoella/rhoella#202):
    a usage name the record lacks truncates at its last dash toward
    "default" (TR35). An unknown category is loud; an unknown locale is
    None."""
    name = str(category)
    if name not in UNIT_PREFERENCE_CATEGORIES:
        raise CldrError(
            f"unknown unit category {_inspect(name)} "
            f"({', '.join(UNIT_PREFERENCE_CATEGORIES)})")
    record = unit_preferences(locale)
    if record is None:
        return None
    usages = record.get(name)
    if usages is None:
        return None
    return _unit_preference_usage(usages, str(usage))


def _unit_preference_usage(usages: dict, usage: str):
    name = usage
    while name != "default":
        if name in usages:
            return usages[name]
        dash = name.rfind("-")
        name = name[:dash] if dash >= 0 else "default"
    return usages.get("default")


def parent_locale(locale: str = "en-US") -> str:
    """The CLDR parent of a locale (rhoella/rhoella#206): the explicit
    parentLocale override when one is registered (en-AU -> en-001,
    zh-Hant-MO -> zh-Hant-HK, hi-Latn -> en-IN), else the nonlikelyScript
    rule (a lang-script locale whose script is not the language's likely
    script has und), else the default truncation (a single-subtag
    locale's parent is und). Always a string."""
    artifact = _load_artifact("parent-locales.json")
    locale_id = str(locale).replace("_", "-")
    parents = artifact["parent_locales"]
    if locale_id in parents:
        return parents[locale_id]
    root = artifact["nonlikely_script"]
    parts = locale_id.split("-")
    if (len(parts) == 2 and len(parts[1]) == 4
            and parts[1].isascii() and parts[1].isalpha()):
        likely = artifact["likely_scripts"].get(parts[0])
        if likely is not None and likely.lower() != parts[1].lower():
            return root
    if len(parts) <= 1:
        return root
    return "-".join(parts[:-1])


def collation_parent(locale: str = "en-US") -> str | None:
    """The collation-component parent override of a locale
    (rhoella/rhoella#206), or None."""
    artifact = _load_artifact("parent-locales.json")
    return artifact["collations"].get(str(locale).replace("_", "-"))


def maximize_locale(locale: str = "en-US") -> str | None:
    """The CLDR likely subtags for a locale (rhoella/rhoella#209): TR35's
    Add Likely Subtags — the most likely full lang-Script-Region form
    (zh-TW -> zh-Hant-TW, und-Arab-AF -> fa-Arab-AF, en-ZZ ->
    en-Latn-US). None when no lookup entry matches."""
    table = _load_artifact("likely-subtags.json")["likely_subtags"]
    return _maximize_locale_in(table, str(locale))


def minimize_locale(locale: str = "en-US", favor: str = "region") -> str | None:
    """The CLDR likely subtags minimized (rhoella/rhoella#209): TR35's
    Remove Likely Subtags — the shortest trial (language, then
    language-region, then language-script; favor "script" flips the last
    two) that maximizes back to the locale's maximum. An unknown favor
    is loud; None when the locale has no likely entry."""
    name = str(favor)
    if name not in ("region", "script"):
        raise CldrError(f"unknown minimize favor {_inspect(name)} (region, script)")
    table = _load_artifact("likely-subtags.json")["likely_subtags"]
    maximum = _maximize_locale_in(table, str(locale))
    if maximum is None:
        return None
    language, script, region = maximum.split("-")
    if name == "script":
        trials = (language, f"{language}-{script}", f"{language}-{region}")
    else:
        trials = (language, f"{language}-{region}", f"{language}-{script}")
    for trial in trials:
        if _maximize_locale_in(table, trial) == maximum:
            return trial
    return maximum


def _parse_locale_id(locale: str):
    parts = locale.replace("_", "-").split("-")
    language = parts[0].lower() if parts else ""
    script = None
    region = None
    for part in parts[1:]:
        if (script is None and len(part) == 4 and part.isascii()
                and part.isalpha()):
            script = part[0].upper() + part[1:].lower()
        elif (region is None and
              ((len(part) == 2 and part.isascii() and part.isalpha()) or
               (len(part) == 3 and part.isascii() and part.isdigit()))):
            region = part.upper()
    if script == "Zzzz":
        script = None
    if region == "ZZ":
        region = None
    return language, script, region


def _maximize_locale_in(table: dict, locale: str) -> str | None:
    language, script, region = _parse_locale_id(locale)
    if not language:
        return None
    if language != "und" and script and region:
        return f"{language}-{script}-{region}"
    keys = []
    if script and region:
        keys.append(f"{language}-{script}-{region}")
    if script:
        keys.append(f"{language}-{script}")
    if region:
        keys.append(f"{language}-{region}")
    keys.append(language)
    match = None
    for key in keys:
        if key in table:
            match = table[key]
            break
    if match is None:
        return None
    m_language, m_script, m_region = match.split("-")
    out_language = m_language if language == "und" else language
    return f"{out_language}-{script or m_script}-{region or m_region}"


def calendar_symbols(locale: str, calendar: str = "gregorian") -> dict | None:
    """The symbol tables for a calendar in a locale (rhoella/rhoella#169):
    months, days, dayPeriods, quarters, eras — gregorian by default, plus
    the sixteen non-gregorian CLDR calendars. None for a locale the
    package lacks; an unknown calendar name raises CldrError."""
    name = str(calendar)
    if name not in CALENDARS:
        raise CldrError(
            f"unknown calendar {_inspect(name)} ({', '.join(CALENDARS)})")
    key = _resolve(locale, calendar_locales())
    if not key:
        return None
    return _load_artifact(f"calendars/{key}.json")[name]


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
    key = _resolve(locale, tuple(records.keys()))
    return None if key is None else records[key]


DISPLAY_KINDS = {
    "language": "languages", "languages": "languages",
    "script": "scripts", "scripts": "scripts",
    "territory": "territories", "territories": "territories",
    # The setting vocabulary (rhoella/rhoella#171).
    "key": "keys", "keys": "keys", "type": "types", "types": "types",
}


def display_name(code: str, locale: str = "en-US",
                 kind: str = "language") -> str | None:
    """The display name for a code (language, script, territory, or the
    setting vocabulary: key / type — rhoella#171) in a locale
    (rhoella#39): display_name("de", "fr") → "allemand". A setting
    VALUE is addressed by its compound "key@value" code
    ("calendar@buddhist") — the types map is nested. None for a code or
    locale the package lacks — the locale-function fallback law; an
    unknown kind raises the named error."""
    table = DISPLAY_KINDS.get(kind)
    if table is None:
        raise CldrError(
            f"unknown display-name kind {_inspect(kind)} (language, script, territory, key, type)")
    keys = _artifact_locale_keys("display-names")
    key = _resolve(locale, keys)
    if key is None:
        return None
    artifact = _load_artifact(f"display-names/{key}.json")
    if table == "types":
        type_key, sep, type_value = str(code).partition("@")
        if not sep:
            return None
        return (artifact.get("types") or {}).get(type_key, {}).get(type_value)
    entries = artifact.get(table) or {}
    return entries.get(code)


def code_pattern(kind: str, locale: str = "en-US") -> str | None:
    """The code pattern for a display-name kind (rhoella/rhoella#171):
    "Language: {0}" / "Script: {0}" / "Region: {0}" — the {0} stays the
    host's to fill. None for a locale the package lacks; an unknown
    kind raises the named error."""
    if kind not in ("language", "script", "territory"):
        raise CldrError(
            f"unknown code pattern kind {_inspect(kind)} (language, script, territory)")
    keys = _artifact_locale_keys("display-names")
    key = _resolve(locale, keys)
    if key is None:
        return None
    artifact = _load_artifact(f"display-names/{key}.json")
    return (artifact.get("code_patterns") or {}).get(kind)


def locale_display_pattern(locale: str = "en-US") -> dict | None:
    """The locale display pattern (rhoella/rhoella#437): the three CLDR
    patterns a host composes localized display names with —
    locale_pattern ("{0} ({1})"), locale_separator ("{0}, {1}") and
    locale_key_type_pattern ("{0}: {1}"). None for a locale the package
    lacks."""
    keys = _artifact_locale_keys("display-names")
    key = _resolve(locale, keys)
    if key is None:
        return None
    artifact = _load_artifact(f"display-names/{key}.json")
    return artifact.get("locale_display_pattern")


def subdivision_names(locale: str = "en-US") -> dict | None:
    """The subdivision display names (rhoella/rhoella#435): the CLDR
    cldr-subdivisions-full record through the subtag ladder — names
    (code → display name), locale and inherited_from. English carries the
    full table; the other locales the localized entries they define.
    None for a locale the package carries none for."""
    table = _load_artifact("subdivision-names.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    return table.get(key) if key else None


def subdivision_name(code: str, locale: str = "en-US") -> str | None:
    """One subdivision display name (rhoella/rhoella#435): None for an
    unknown code or locale."""
    record = subdivision_names(locale)
    if record is None:
        return None
    return (record.get("names") or {}).get(str(code))


# The unit vocabulary (the units-domain model): the localized display
# names, per-count patterns and compound patterns a renderer needs to
# localize a measurement — the number itself renders in plurimath
# (rhoella#36): a pattern's {0} is the host's to fill. The fallback law
# holds for LOCALES (None through the subtag ladder); an unknown form,
# compound or category, and a unit the package does not carry, are loud
# CldrErrors — no English fallback.
UNIT_FORMS = ("long", "short", "narrow")
UNIT_COMPOUNDS = ("per", "times", "power2", "power3")
COUNTED_COMPOUNDS = ("power2", "power3")
PLURAL_CATEGORIES = ("zero", "one", "two", "few", "many", "other")


def _unit_form(form: str) -> str:
    if form not in UNIT_FORMS:
        raise CldrError(
            f"unknown unit form {_inspect(form)} (long, short, narrow)")
    return form


def _unit_locales() -> list:
    return _artifact_locale_keys("units")


def _unit_locale(locale: str) -> str | None:
    return _resolve(locale, _unit_locales())


def unit_ids(locale: str = "en-US", form: str = "long") -> list:
    """The baked unit ids for a locale and form (the type-unit ids,
    e.g. "length-kilometer", "speed-kilometer-per-hour") — the Fluent
    NUMBER unit: option resolves Intl-style core unit identifiers
    against this list (rhoella/rhoella#441). [] for a locale the
    package lacks."""
    form = _unit_form(form)
    key = _unit_locale(locale)
    if key is None:
        return []
    artifact = _load_artifact(f"units/{key}.json")
    return sorted((artifact.get("forms", {}).get(form) or {}).keys())


def _unit_entry(unit: str, locale: str, form: str) -> dict | None:
    form = _unit_form(form)
    key = _unit_locale(locale)
    if key is None:
        return None
    artifact = _load_artifact(f"units/{key}.json")
    entry = artifact.get("forms", {}).get(form, {}).get(unit)
    if entry is None:
        raise CldrError(
            f"no unit {_inspect(unit)} in the package "
            f"(form {_inspect(form)}, locale {_inspect(key)})")
    return entry


def _count_category(count, locale: str) -> str:
    name = str(count)
    stripped = name.strip()
    numeric = stripped.startswith("-") or stripped.replace(".", "", 1).isdigit()
    if numeric and stripped:
        from .plural_rules import PluralRules

        return PluralRules.category(stripped, locale)
    if stripped not in PLURAL_CATEGORIES:
        raise CldrError(f"unknown plural category {_inspect(count)}")
    return stripped


def unit_name(unit: str, locale: str = "en-US", form: str = "long") -> str | None:
    """The unit's display name ("kilometers") in a locale and form; None
    for a locale the package lacks — the locale-function fallback law."""
    entry = _unit_entry(unit, locale, form)
    return None if entry is None else entry.get("displayName")


def unit_pattern(unit: str, count, locale: str = "en-US",
                 form: str = "long") -> str | None:
    """The unit's pattern for a count ("{0} kilometers"): the count is
    the NUMBER (a string or number — the plural category derives through
    the package's rules) or a category name a host that already knows it
    passes directly; None for a locale the package lacks."""
    entry = _unit_entry(unit, locale, form)
    if entry is None:
        return None
    category = _count_category(count, locale)
    patterns = entry.get("patterns") or {}
    pattern = patterns.get(category) or patterns.get("other")
    if pattern is None:
        key = _unit_locale(locale)
        raise CldrError(
            f"no {_inspect(category)} pattern for unit {_inspect(unit)} "
            f"(locale {_inspect(key)})")
    return pattern


DATE_FIELDS = ("year", "quarter", "month", "week", "day", "weekday",
               "hour", "minute", "second")
RELATIVE_DIRECTIONS = ("future", "past")


def _date_field_locale(locale: str) -> str | None:
    return _resolve(locale, _artifact_locale_keys("date-fields"))


def _date_field_entry(field: str, locale: str) -> dict | None:
    if field not in DATE_FIELDS:
        raise CldrError(
            f"unknown date field {_inspect(field)} ({', '.join(DATE_FIELDS)})")
    key = _date_field_locale(locale)
    if key is None:
        return None
    entry = _load_artifact(f"date-fields/{key}.json").get("fields", {}).get(field)
    if entry is None:
        raise CldrError(
            f"no date field {_inspect(field)} in the package "
            f"(locale {_inspect(key)})")
    return entry


def date_field_name(field: str, locale: str = "en-US") -> str | None:
    """The relative-date vocabulary (cldr-dates-full's fields): the
    field's display name ("day" / "jour"). None for a locale the
    package lacks — the locale-function fallback law."""
    entry = _date_field_entry(field, locale)
    if entry is None:
        return None
    name = entry.get("displayName")
    if name is None:
        raise CldrError(
            f"no display name for field {_inspect(field)} "
            f"(locale {_inspect(_date_field_locale(locale))})")
    return name


def relative_date(field: str, offset: int, locale: str = "en-US") -> str | None:
    """The exact relative for an offset ("yesterday" for day/-1).
    None for an offset the locale lacks an exact form for (a lookup
    miss, like a missing skeleton)."""
    entry = _date_field_entry(field, locale)
    if entry is None:
        return None
    return (entry.get("relative") or {}).get(str(offset))


def relative_time_pattern(field: str, count, locale: str = "en-US",
                          direction: str = "future") -> str | None:
    """The relative-time pattern for a count ("{0} days ago"): the
    count is the NUMBER (the plural category derives through the
    package's rules) or a category name passed directly — the units
    family's contract; the {0} stays the host's to fill. None for a
    locale the package lacks."""
    if direction not in RELATIVE_DIRECTIONS:
        raise CldrError(
            f"unknown relative direction {_inspect(direction)} (future, past)")
    entry = _date_field_entry(field, locale)
    if entry is None:
        return None
    category = _count_category(count, locale)
    key = _date_field_locale(locale)
    table = (entry.get("relativeTime") or {}).get(direction) or {}
    pattern = table.get(category) or table.get("other")
    if pattern is None:
        raise CldrError(
            f"no {_inspect(category)} {direction} pattern for field "
            f"{_inspect(field)} (locale {_inspect(key)})")
    return pattern


def _time_zone_width_kind(width, kind) -> tuple[str, str]:
    name = str(width)
    if name not in TIME_ZONE_WIDTHS:
        raise CldrError(f"unknown time zone width {_inspect(name)} (long, short)")
    label = str(kind)
    if label not in TIME_ZONE_KINDS:
        raise CldrError(
            f"unknown time zone kind {_inspect(label)} "
            "(generic, standard, daylight)")
    return name, label


def _time_zone_locale(locale: str) -> str | None:
    return _resolve(locale, _artifact_locale_keys("time-zones"))


def time_zone_metazone(zone: str) -> str | None:
    """The current metazone of a time zone (rhoella/rhoella#184): the
    derived zone → metazone map. None for a zone the package does not
    map."""
    return (_load_artifact("time-zone-metazones.json")
            .get("metazones", {}).get(str(zone)))


def time_zone_name(zone: str, locale: str = "en-US", width: str = "long",
                   kind: str = "generic") -> str | None:
    """The localized name for a time zone (rhoella/rhoella#184): the
    zone's own table name when the locale carries one (CLDR 49:
    Etc/UTC), else the name of the zone's current metazone. None for a
    zone or locale the package lacks; an unknown width or kind raises
    CldrError."""
    width_name, kind_name = _time_zone_width_kind(width, kind)
    key = _time_zone_locale(locale)
    if key is None:
        return None
    record = _load_artifact(f"time-zones/{key}.json")
    own = (((record.get("zones") or {}).get(str(zone)) or {})
           .get(width_name, {}).get(kind_name))
    if own:
        return own
    metazone = time_zone_metazone(zone)
    if metazone is None:
        return None
    return (((record.get("metazones") or {}).get(metazone) or {})
            .get(width_name, {}).get(kind_name))


def time_zone_exemplar_city(zone: str, locale: str = "en-US") -> str | None:
    """The locale's exemplar city for a time zone (rhoella/rhoella#184)."""
    key = _time_zone_locale(locale)
    if key is None:
        return None
    record = _load_artifact(f"time-zones/{key}.json")
    entry = (record.get("zones") or {}).get(str(zone)) or {}
    return entry.get("exemplar_city")


def metazone_name(metazone: str, locale: str = "en-US", width: str = "long",
                  kind: str = "generic") -> str | None:
    """The localized name of a CLDR metazone (rhoella/rhoella#184)."""
    width_name, kind_name = _time_zone_width_kind(width, kind)
    key = _time_zone_locale(locale)
    if key is None:
        return None
    record = _load_artifact(f"time-zones/{key}.json")
    return (((record.get("metazones") or {}).get(str(metazone)) or {})
            .get(width_name, {}).get(kind_name))


def time_zone_formats(locale: str = "en-US") -> dict | None:
    """The locale's time zone format templates (rhoella/rhoella#184)."""
    key = _time_zone_locale(locale)
    if key is None:
        return None
    return _load_artifact(f"time-zones/{key}.json").get("formats")


DATE_KINDS = ("date", "time", "datetime")
DATE_WIDTHS = ("full", "long", "medium", "short")


def _date_format_locale(locale: str) -> str | None:
    return _resolve(locale, _artifact_locale_keys("date-formats"))


def date_pattern(locale: str = "en-US", kind: str = "date",
                 format: str = "long") -> str | None:
    """The date/time format patterns (cldr-dates-full's gregorian): the
    twelve standard patterns (date/time/datetime x full/long/medium/
    short). Rhoella owns the PATTERNS — a datetime pattern composes
    date and time through {1}/{0}, which stay the host's to fill. None
    for a locale the package lacks; an unknown kind or width raises
    CldrError."""
    kind_name = str(kind)
    if kind_name not in DATE_KINDS:
        raise CldrError(
            f"unknown date kind {_inspect(kind_name)} (date, time, datetime)")
    width = str(format)
    if width not in DATE_WIDTHS:
        raise CldrError(
            f"unknown date format {_inspect(width)} (full, long, medium, short)")
    key = _date_format_locale(locale)
    if key is None:
        return None
    artifact = _load_artifact(f"date-formats/{key}.json")
    return artifact.get("formats", {}).get(kind_name, {}).get(width)


def date_skeleton(locale: str = "en-US", skeleton: str = "") -> str | None:
    """The pattern for a CLDR skeleton ("yMd" → "M/d/y") — ICU's
    skeleton API surface. None for a skeleton or locale the package
    lacks (a lookup miss, not an error)."""
    key = _date_format_locale(locale)
    if key is None:
        return None
    artifact = _load_artifact(f"date-formats/{key}.json")
    return artifact.get("skeletons", {}).get(skeleton)


def _date_intervals_locale(locale: str) -> str | None:
    return _resolve(locale, _artifact_locale_keys("date-intervals"))


def date_interval_patterns(locale: str, skeleton: str) -> dict | None:
    """The date interval formats (cldr-dates-full's intervalFormats,
    rhoella/rhoella#166): the skeleton greatest-difference map
    ({"d": "MMM d – d, y", ...}). Rhoella owns the PATTERNS — the
    {0}/{1} placeholders stay the host's to fill. None for a locale
    the package lacks and for a skeleton the artifact lacks (a lookup
    miss, not an error)."""
    key = _date_intervals_locale(locale)
    if key is None:
        return None
    artifact = _load_artifact(f"date-intervals/{key}.json")
    return artifact.get("skeletons", {}).get(skeleton)


def date_interval_pattern(locale: str, skeleton: str,
                          greatest_difference: str) -> str | None:
    """The interval pattern for two datetimes whose greatest difference
    is greatest_difference ("y"/"M"/"d"/"H"/"m"/"a"/...): the skeleton's
    pattern for that component, or the locale's intervalFormatFallback
    when the skeleton lacks the component (ICU's composition law).
    None for a locale or skeleton the package lacks, and when no
    fallback is prescribed."""
    key = _date_intervals_locale(locale)
    if key is None:
        return None
    artifact = _load_artifact(f"date-intervals/{key}.json")
    patterns = artifact.get("skeletons", {}).get(skeleton)
    if patterns is None:
        return None
    return patterns.get(greatest_difference) or artifact.get("fallback")


def interval_format_fallback(locale: str) -> str | None:
    """The locale's intervalFormatFallback template ("{0} – {1}").
    None for a locale the package lacks."""
    key = _date_intervals_locale(locale)
    if key is None:
        return None
    artifact = _load_artifact(f"date-intervals/{key}.json")
    return artifact.get("fallback")


CURRENCY_FORMS = ("standard", "narrow")


def _currency_form(form: str) -> str:
    if form not in CURRENCY_FORMS:
        raise CldrError(
            f"unknown currency form {_inspect(form)} (standard, narrow)")
    return form


def _currency_locale(locale: str) -> str | None:
    return _resolve(locale, _artifact_locale_keys("currencies"))


def _currency_entry(code: str, locale: str) -> dict | None:
    key = _currency_locale(locale)
    if key is None:
        return None
    entry = _load_artifact(f"currencies/{key}.json").get("currencies", {}).get(code)
    if entry is None:
        raise CldrError(
            f"no currency {_inspect(code)} in the package "
            f"(locale {_inspect(key)})")
    return entry


def currency_name(code: str, locale: str = "en-US") -> str | None:
    """The currency's display name ("US Dollar" / "dollar des États-Unis")
    in a locale; None for a locale the package lacks — the
    locale-function fallback law."""
    entry = _currency_entry(code, locale)
    return None if entry is None else entry.get("name")


def currency_symbol(code: str, locale: str = "en-US",
                    form: str = "standard") -> str | None:
    """The currency's symbol ("$" / "$US"); `form` selects the narrow
    symbol where the locale distinguishes one. CLDR's own fallback laws
    apply — a missing narrow symbol resolves to the standard symbol, and
    a currency CLDR ships no symbol for (TRY and RUB lost theirs)
    resolves to its ISO-4217 code, as ICU does. None for a locale the
    package lacks."""
    form = _currency_form(form)
    entry = _currency_entry(code, locale)
    if entry is None:
        return None
    symbol = (entry.get("narrow") or entry.get("symbol")) \
        if form == "narrow" else entry.get("symbol")
    return symbol if symbol is not None else code


def currency_pattern(code: str, count, locale: str = "en-US") -> str | None:
    """The currency's amount pattern for a count ("{0} US dollar"): the
    count is the NUMBER (the plural category derives through the
    package's rules) or a category name passed directly — the units
    family's unit_pattern contract; None for a locale the package
    lacks."""
    entry = _currency_entry(code, locale)
    if entry is None:
        return None
    category = _count_category(count, locale)
    patterns = entry.get("patterns") or {}
    pattern = patterns.get(category) or patterns.get("other")
    if pattern is None:
        key = _currency_locale(locale)
        raise CldrError(
            f"no {_inspect(category)} pattern for currency {_inspect(code)} "
            f"(locale {_inspect(key)})")
    return pattern


def unit_compound_pattern(compound: str, count=None, locale: str = "en-US",
                          form: str = "long") -> str | None:
    """A compound pattern: per ("{0} per {1}"), times ("{0}-{1}"),
    power2 ("square {0}") and power3 ("cubic {0}"); the powers carry
    per-category forms — pass a count to select one; None for a locale
    the package lacks."""
    if compound not in UNIT_COMPOUNDS:
        raise CldrError(
            f"unknown unit compound {_inspect(compound)} (per, times, power2, power3)")
    form = _unit_form(form)
    if count is not None and compound not in COUNTED_COMPOUNDS:
        raise CldrError(f"unit compound {_inspect(compound)} takes no count")
    key = _unit_locale(locale)
    if key is None:
        return None
    table = _load_artifact(f"units/{key}.json").get("compound", {}).get(form)
    if table is None:
        raise CldrError(
            f"no unit compound {_inspect(compound)} in the package "
            f"(form {_inspect(form)}, locale {_inspect(key)})")
    if count is None:
        return table.get(compound)
    category = _count_category(count, locale)
    counts = table.get(f"{compound}_counts") or {}
    return counts.get(category) or counts.get("other") or table.get(compound)


# The composed-unit vocabulary (rhoella/rhoella#168): the mixed-unit
# (unit sequence, TR35) composition over the unit listPattern widths,
# the durationUnit patterns, and the coordinateUnit names/templates.
DURATION_TYPES = ("hm", "hms", "ms")
COORDINATE_DIRECTIONS = ("east", "north", "south", "west")
_UNIT_SEQUENCE_STYLES = {"long": "standard", "short": "short", "narrow": "narrow"}


def unit_sequence(items, locale: str = "en-US", form: str = "long") -> str:
    """The mixed-unit composition (TR35 Unit Sequences): join
    already-localized unit quantities with the locale's unit listPattern
    at the width the form names — long uses <listPattern type="unit">,
    short unit-short, narrow unit-narrow. The list law's ", " join is
    the locale-miss fallback."""
    form = _unit_form(form)
    return list(items, locale=locale, conj="unit",
                style=_UNIT_SEQUENCE_STYLES[form])


def duration_pattern(kind: str, locale: str = "en-US") -> str | None:
    """The durationUnit pattern ("h:mm" / "h:mm:ss" / "m:ss") for a
    skeleton type; None for a locale the package lacks."""
    name = str(kind)
    if name not in DURATION_TYPES:
        raise CldrError(
            f"unknown duration type {_inspect(name)} (hm, hms, ms)")
    key = _unit_locale(locale)
    if key is None:
        return None
    return _load_artifact(f"units/{key}.json").get(
        "duration_patterns", {}).get(name)


def _coordinate_unit_table(locale: str, form: str) -> dict | None:
    form = _unit_form(form)
    key = _unit_locale(locale)
    if key is None:
        return None
    return _load_artifact(f"units/{key}.json").get(
        "coordinate_unit", {}).get(form)


def coordinate_unit_name(locale: str = "en-US", form: str = "long") -> str | None:
    """The coordinateUnit display name ("cardinal direction" /
    "direction") per form; None for a locale the package lacks."""
    table = _coordinate_unit_table(locale, form)
    return None if table is None else table.get("displayName")


def coordinate_unit_pattern(direction: str, locale: str = "en-US",
                            form: str = "long") -> str | None:
    """The coordinateUnit direction template ("{0} east" / "東経{0}") for
    east/north/south/west per form; None for a locale the package lacks."""
    name = str(direction)
    if name not in COORDINATE_DIRECTIONS:
        raise CldrError(
            f"unknown coordinate direction {_inspect(name)} (east, north, south, west)")
    table = _coordinate_unit_table(locale, form)
    return None if table is None else table.get(name)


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
    config = {key: value for key, value in record.items()
              if not key.endswith("_pattern")}
    config["minimum_grouping_digits"] = int(record.get("minimum_grouping_digits", 0))
    config["patterns"] = {"decimal": pattern,
                          "percent": record.get("percent_pattern"),
                          "currency": record.get("currency_pattern")}
    config["grouping"] = _grouping_sizes(pattern or "")
    return config


def number_patterns(locale: str = "en-US") -> dict | None:
    """The remaining number config for a locale (rhoella/rhoella#436): the
    scientific format pattern, the rational (fraction) patterns and the
    misc patterns (approximately / atLeast / atMost / range) — beside the
    decimal/percent/currency patterns of number_symbols. None for a
    locale the package lacks."""
    table = _load_artifact("number-patterns.json")["locales"]
    key = _resolve(locale, tuple(table.keys()))
    return table.get(key) if key else None


def list(items, locale: str = "en-US", conj: str = "and",
         style: str = "standard") -> str:
    """Join already-localized items with the locale's listPattern
    (start/middle/end/"2" composition). Locales or types the package
    lacks fall back to the bare ", " join — the same fallback law as
    plurals."""
    style_name = str(style)
    if style_name not in ("standard", "short", "narrow"):
        raise CldrError(
            f"unknown list style {_inspect(style_name)} (standard, short, narrow)")
    base_type = LIST_TYPES.get(conj)
    if base_type is None:
        raise CldrError(f"unknown list conjunction {_inspect(conj)}")
    # The width variants refine the conjunction's base type (en
    # standard-short: "{0}, & {1}"); a locale that lacks the variant
    # falls to the base type, then to the bare ", " join.
    list_type = base_type if style_name == "standard" else f"{base_type}-{style_name}"
    key = _resolve(locale, list_locales())
    patterns = None
    if key is not None:
        types = list_patterns().get(key, {}).get("types", {})
        patterns = types.get(list_type)
        if patterns is None and style_name != "standard":
            patterns = types.get(base_type)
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


def rbnf_rulesets(locale: str = "en-US") -> dict:
    """The RBNF discovery surface: the locale's public rulesets — the
    baked groups' single-% entries with the prefix stripped, the names
    spellout/ordinal accept — and the roles map (the bake's citation
    cardinal/ordinal as bare names, None where CLDR has none). Private
    %% rulesets stay out: mid-word glue that renders nonsense on direct
    entry. Raises CldrError for a locale the package lacks — the rbnf
    family's loud law."""
    data = rbnf(locale)
    if data is None:
        raise CldrError(_no_locale_message(locale, "rbnf"))

    roles = {}
    for role, path in data.get("roles", {}).items():
        roles[role] = None if path is None else path.split("/", 1)[1].removeprefix("%")

    rulesets: list = []
    for group_name in ("OrdinalRules", "SpelloutRules"):
        for key in data.get(group_name, {}).keys():
            if key.startswith("%%"):
                continue
            name = key.removeprefix("%")
            if name not in rulesets:
                rulesets.append(name)
    return {"roles": roles, "rulesets": rulesets}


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


def delimiters(locale: str) -> dict | None:
    """The per-locale CLDR delimiters (rhoella-cldr >= 0.2.7, rhoella#93):
    quotation_start/end and alternate_quotation_start/end — the
    punctuation profiles' quotes basis. None for locales the package
    lacks — the fallback law."""
    key = _resolve(locale, delimiter_locales())
    if not key:
        return None
    return _load_artifact(f"delimiters/{key}.json")["delimiters"]


def calendar_locales() -> list:
    return Data.index("calendars", lambda: _artifact_locale_keys("calendars"))


def delimiter_locales() -> list:
    return Data.index("delimiters", lambda: _artifact_locale_keys("delimiters"))


def list_locales() -> list:
    return Data.index("list-patterns", lambda: [*list_patterns().keys()])


def rbnf_locales() -> list:
    return Data.index("rbnf", lambda: _artifact_locale_keys("rbnf"))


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
    # Compiled state: the RBNF group cache lives in the Context layer,
    # never in Data — and dies with the data it was compiled from.
    key = (locale, group_name)
    group = Context.groups.get(key)
    if group is None:
        group = Group(data[group_name], locale)
        Context.groups[key] = group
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
        f"ruleset {_inspect(ruleset)} not found for this locale (roles: {_inspect(roles)})")


def _no_locale_message(locale: str, kind: str) -> str:
    return (
        f"no baked {kind} data for locale {_inspect(locale)} (package carries: "
        f"{', '.join(locales())}; extend LOCALES in tools/bake_cldr.rb "
        f"and re-bake)"
    )

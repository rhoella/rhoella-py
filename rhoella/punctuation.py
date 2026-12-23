"""The construct-typed punctuation profiles (rhoella#90/#93): the port of
the reference's ``Rhoella::Punctuation``. The profiles are l10n CONFIG a
renderer reads — nothing here inserts a mark into text or decides where
a sentence ends.

The family ships inside the package (``rhoella/punctuation_profiles/``,
the suite snapshot's canonical JSON) and mirrors the sealed gem
profiles; every file is checksum-verified against the family's own
manifest on first use, and a profile that violates the fixed construct
inventory is a named error, never a ``None`` deep in a renderer.

Resolution: the alias rungs first (``ja-JP``→``ja``, ``zh``→``zh-CN``),
then right-subtag stripping (``ja-JP-u-ca-japanese``→``ja``), exactly
the reference's ladder — a locale tag is not a tradition, and there is
never a silent fallback to another locale's punctuation."""

from __future__ import annotations

import hashlib
import json
import re
import types
from pathlib import Path

from . import cldr as _cldr_pkg
from ._inspect import inspect as _inspect
from .data import Data

_DATA_DIR = Path(__file__).resolve().parent / "punctuation_profiles"

#: The schema tag a profile file must carry.
SCHEMA = "rhoella.punctuation/v1"

#: The construct inventory every profile carries: a profile may declare a
#: construct unused but may neither omit one nor invent a new one.
CONSTRUCTS = (
    "sentence",
    "pause",
    "forbidden_marks",
    "unused_marks",
    "quote",
    "parenthetical",
    "label",
    "range",
    "ellipsis",
    "repetition",
    "dash",
    "emphasis",
    "proper_name",
    "separator",
    "slash",
    "title",
    "list_marker",
    "reference",
    "boundary_spacing",
    "position",
)


class PunctuationError(_cldr_pkg.Error):
    """Raised when the profiles cannot serve a request: a locale or
    variant they lack (naming what is available), a broken or missing
    seal, a shape that violates the fixed construct inventory."""


# The family manifest and the verified profiles are global read-only
# data: they live in the Data layer (./data.py) and reset with the
# package (set_cldr_data).


def _family_manifest() -> dict:
    if Data.punctuation_manifest is None:
        path = _DATA_DIR / "manifest.json"
        try:
            raw = path.read_text(encoding="utf-8")
        except FileNotFoundError as exc:
            raise PunctuationError(
                f"the punctuation family manifest is missing at {path} — reinstall the package"
            ) from exc
        parsed = json.loads(raw)
        if parsed.get("schema") != SCHEMA:
            raise PunctuationError(
                f"the punctuation family manifest carries schema {parsed.get('schema')!r}, not {_inspect(SCHEMA)}"
            )
        Data.punctuation_manifest = parsed
    return Data.punctuation_manifest


def _load_profile(locale: str) -> types.MappingProxyType:
    cached = Data.profiles.get(locale)
    if cached is not None:
        return cached
    entry = _family_manifest().get("profiles", {}).get(locale)
    if entry is None:
        raise PunctuationError(f"profile {_inspect(locale)} is not in the seal")
    path = _DATA_DIR / entry["file"]
    raw = path.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if actual != entry.get("sha256"):
        raise PunctuationError(
            f"checksum mismatch for {_inspect(entry['file'])}: expected {entry.get('sha256')}, "
            f"got {actual} — the sealed profile was modified"
        )
    data = json.loads(raw.decode("utf-8"))
    _validate(data, locale)
    _materialize(data)
    frozen = _freeze(data)
    Data.profiles[locale] = frozen
    return frozen


def _validate(data: dict, locale: str) -> None:
    if data.get("schema") != SCHEMA:
        raise PunctuationError(f"profile {_inspect(locale)} does not carry schema {_inspect(SCHEMA)}")
    if data.get("locale") != locale:
        raise PunctuationError(f"profile {_inspect(locale)} does not name its own locale")
    language_code = data.get("languageCode")
    script_code = data.get("scriptCode")
    if not language_code:
        raise PunctuationError(f"profile {_inspect(locale)} carries no languageCode")
    if not script_code:
        raise PunctuationError(f"profile {_inspect(locale)} carries no scriptCode")
    if not locale.startswith(f"{language_code}-{script_code}"):
        raise PunctuationError(
            f"profile {_inspect(locale)} does not start with its own identity "
            f"{language_code}-{script_code}"
        )
    variants = data.get("variants")
    if not isinstance(variants, dict) or not variants:
        raise PunctuationError(f"profile {_inspect(locale)} carries no variants")
    fallback = data.get("default_variant")
    if fallback not in variants:
        raise PunctuationError(
            f"profile {_inspect(locale)} names default variant {_inspect(fallback)}, which it does not carry"
        )
    for name, variant in variants.items():
        constructs = (variant or {}).get("constructs") or {}
        missing = [c for c in CONSTRUCTS if c not in constructs]
        extra = [c for c in constructs if c not in CONSTRUCTS]
        if missing or extra:
            raise PunctuationError(
                f"variant {locale}/{name} must carry exactly the construct inventory "
                f"(missing: {_inspect(missing)}, unknown: {_inspect(extra)})"
            )


def _freeze(value):
    if isinstance(value, dict):
        return types.MappingProxyType({k: _freeze(v) for k, v in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(v) for v in value)
    return value


def _legacy_map() -> dict[str, str]:
    """The seal's legacy map (rhoella#102): legacy tags convert WHOLE,
    with a loud warning — a Hant tag can never inherit the Simplified
    mapping."""
    return _family_manifest().get("legacy", {})


def _materialize(data: dict) -> dict:
    """A construct that declares named alternatives (default_form + forms,
    the 甲式/乙式 shape) materializes its DEFAULT form onto the construct:
    every construct carries its active shape directly, ``selected_form``
    records the choice for the override tier (rhoella#103), and the forms
    map survives beside it for the override validation."""
    for variant in (data.get("variants") or {}).values():
        constructs = variant.get("constructs") or {}
        for name, construct in list(constructs.items()):
            if not isinstance(construct, dict):
                continue  # forbidden_marks/unused_marks are plain lists
            forms = construct.get("forms")
            fallback = construct.get("default_form")
            if not isinstance(forms, dict) or not fallback:
                continue
            selected = forms.get(fallback)
            if selected is None:
                raise PunctuationError(
                    f"construct {_inspect(name)} names default form {_inspect(fallback)}, "
                    "which its forms do not carry"
                )
            merged = {k: v for k, v in construct.items() if k != "forms"}
            merged.update(selected)
            merged["selected_form"] = fallback
            merged["forms"] = forms
            constructs[name] = merged
    return data


def _language_aliases() -> dict[str, str]:
    """The language-level alias: a BCP-47 primary tag (ja, zh, en) to the
    profile's ISO 639-2/3 languageCode, read off the verified profiles."""
    aliases: dict[str, str] = {}
    for locale in _family_manifest().get("profiles", {}):
        profile = _load_profile(locale)
        language_code = profile.get("languageCode", locale)
        for tag in profile.get("aliases", ()):
            primary = tag.replace("_", "-").split("-")[0]
            aliases.setdefault(primary, language_code)
        primary = locale.split("-")[0]
        aliases.setdefault(primary, language_code)
    return aliases


def _structured_match(request: str) -> str | None:
    tags = request.split("-")
    language = tags[0] if tags else None
    if not language:
        return None
    script = next((t for t in tags[1:] if len(t) == 4), None)  # ISO 15924
    country = next(
        (t for t in tags[1:] if len(t) == 2 or (len(t) == 3 and t.isdigit())), None
    )

    wanted_language = _language_aliases().get(language)
    if not wanted_language:
        return None

    candidates = [
        key
        for key in _family_manifest().get("profiles", {})
        if _load_profile(key).get("languageCode") == wanted_language
    ]
    if script:
        candidates = [
            key for key in candidates
            if _load_profile(key).get("scriptCode") == script
        ]
    if not candidates:
        return None

    if country:
        for key in candidates:
            if _load_profile(key).get("countryCode") == country:
                return key

    # A single country-agnostic candidate resolves whether or not a script
    # or non-splitting region was stated (en-Latn, ja-Jpan-JP); ambiguous
    # (zh-Hant, zho) and script-crossing (zh-Hant-CN) tags stay named
    # misses (rhoella#162, the reference's structured_match).
    if len(candidates) == 1 and _load_profile(candidates[0]).get("countryCode") is None:
        return candidates[0]

    return None  # ambiguous: the script or the region is undecidable


def _resolve(locale: str) -> str | None:
    key = locale.replace("_", "-")
    if key in _family_manifest().get("profiles", {}):
        return key

    legacy = _legacy_map().get(key)
    if legacy:
        import sys

        print(
            f"rhoella: the punctuation profile {_inspect(key)} is legacy — "
            f"resolve {_inspect(legacy)} instead (the seal's legacy map)",
            file=sys.stderr,
        )
        return legacy

    return _structured_match(key)


def _resolved(locale: str) -> str:
    hit = _resolve(locale)
    if hit is None:
        available = ", ".join(_family_manifest().get("profiles", {}))
        raise PunctuationError(
            f"no punctuation profile for locale {_inspect(locale)} (profiles carry: {available})"
        )
    return hit


def _script_subtag(tag: str) -> bool:
    return len(tag) == 4 and bool(re.fullmatch(r"[A-Z][a-z]{3}", tag))


def _country_subtag(tag: str) -> bool:
    return (len(tag) == 2 and bool(re.fullmatch(r"[A-Z]{2}", tag))) or (
        len(tag) == 3 and tag.isdigit()
    )


def _parse_region_arg(region: str | None) -> tuple[str | None, str | None]:
    if region is None or region == "":
        return (None, None)
    parts = region.replace("_", "-").split("-")
    if len(parts) == 1:
        code = parts[0]
        return (None, code if _country_subtag(code) else None)
    rest = parts[1:]
    return (
        next((t for t in rest if _script_subtag(t)), None),
        next((t for t in rest if _country_subtag(t)), None),
    )


def _compose_tag(locale: str, script: str | None = None, region: str | None = None) -> str:
    raw = locale.replace("_", "-")
    if script is None and region is None:
        return raw

    parts = raw.split("-")
    language = parts[0] if parts else None
    if not language:
        return raw

    rest = parts[1:]
    tag_script = next((t for t in rest if _script_subtag(t)), None)
    tag_country = next((t for t in rest if _country_subtag(t)), None)
    reg_script, reg_country = _parse_region_arg(region)
    eff_script = tag_script or reg_script or (script if script and _script_subtag(script) else None)
    eff_country = tag_country or reg_country
    return "-".join(p for p in (language, eff_script, eff_country) if p)


def _resolve_key(locale: str, warn_legacy: bool) -> str | None:
    key = locale.replace("_", "-")
    if key in _family_manifest().get("profiles", {}):
        return key

    legacy = _legacy_map().get(key)
    if legacy:
        if warn_legacy:
            import sys

            print(
                f"rhoella: the punctuation profile {_inspect(key)} is legacy — "
                f"resolve {_inspect(legacy)} instead (the seal's legacy map)",
                file=sys.stderr,
            )
        return legacy

    return _structured_match(key)


def resolve(locale: str, script: str | None = None, region: str | None = None) -> str | None:
    """Resolve a written-language identity to its canonical profile key,
    or ``None`` when no profile matches unambiguously (rhoella#162).
    Accepts a BCP-47 / ISO 24229 tag plus optional ``script`` and
    ``region`` (a bare ISO 3166-1 / UN M.49 code or a full tag like
    ``zh-HK``). Pure lookup — never raises on a miss and never warns."""
    if locale is None or len(locale) == 0:
        return None
    return _resolve_key(_compose_tag(locale, script, region), False)


def metadata(locale: str, script: str | None = None, region: str | None = None) -> dict | None:
    """Canonical identity metadata for a resolvable locale: ``locale``,
    ``languageCode``, ``scriptCode``, ``countryCode`` (when region-bound),
    and ``default_variant``. ``None`` when unresolvable (rhoella#162)."""
    key = resolve(locale, script, region)
    if key is None:
        return None

    data = _load_profile(key)
    out = {"locale": data.get("locale", key)}
    for name in ("languageCode", "scriptCode", "countryCode", "default_variant"):
        value = data.get(name)
        if value is not None:
            out[name] = value
    return out


def locales() -> list[str]:
    """The profile set, in manifest order."""
    return list(_family_manifest().get("profiles", {}))


def variants(locale: str) -> list[str]:
    """The traditions a locale carries, in profile order."""
    return list(_load_profile(_resolved(locale)).get("variants", {}))


def _deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for key, value in override.items():
        existing = out.get(key)
        out[key] = (
            _deep_merge(existing, value)
            if isinstance(existing, dict) and isinstance(value, dict)
            else value
        )
    return out


def _resolve_overrides(variant: dict, overrides: dict, key: str, name: str) -> dict:
    """The override resolution (rhoella#103): a String selects a whole
    form from the construct's own forms map; an object merges
    structurally; anything else is the loud miss."""
    out: dict = {}
    for construct, value in overrides.items():
        if construct not in CONSTRUCTS:
            raise PunctuationError(
                f"override {_inspect(construct)} for {key}/{name} names no construct "
                f"(the inventory carries: {', '.join(CONSTRUCTS)})"
            )
        construct_data = (variant.get("constructs") or {}).get(construct) or {}
        forms = construct_data.get("forms")
        if isinstance(value, str):
            if not isinstance(forms, dict) and not isinstance(forms, types.MappingProxyType):
                raise PunctuationError(
                    f"override {_inspect(construct)} for {key}/{name} names no form the profile "
                    f"carries (forms: none)"
                )
            if not isinstance(forms, dict) and not isinstance(forms, types.MappingProxyType):
                pass
            if value not in forms:
                raise PunctuationError(
                    f"override {_inspect(construct)} for {key}/{name} names no form the profile "
                    f"carries (forms: {', '.join(forms) if isinstance(forms, dict) else 'none'})"
                )
            merged = {
                k: v for k, v in construct_data.items() if k not in ("forms", "default_form")
            }
            merged.update(forms[value])
            merged["selected_form"] = value
            merged["forms"] = forms
            out[construct] = merged
        elif isinstance(value, dict):
            out[construct] = _deep_merge(construct_data, value)
        else:
            raise PunctuationError(
                f"override {_inspect(construct)} for {key}/{name} is {_inspect(value)} — name a form the "
                "profile carries or merge a structure; the profile does not accept prose"
            )
    return out


def profile(locale: str, variant: str | None = None,
            overrides: dict | None = None) -> types.MappingProxyType:
    """The profile for a locale and optional variant — the locale's
    default variant by default. ``overrides`` (rhoella#103) is the
    document override tier: a String names a whole form from the
    construct's own forms map, an object merges structurally, and
    anything else is the loud miss. Config data only; the renderer
    realizes the text. The returned mapping is immutable, like the
    reference's deep-frozen hash."""
    key = _resolved(locale)
    data = _load_profile(key)
    variants_ = data.get("variants", {})
    name = variant if variant is not None else data.get("default_variant")
    if name not in variants_:
        raise PunctuationError(
            f"no punctuation variant {_inspect(name)} for {_inspect(key)} "
            f"(carries: {', '.join(variants_)})"
        )
    found = variants_[name]
    if not overrides:
        return found
    resolved = _resolve_overrides(found, overrides, key, name)
    constructs = _deep_merge(dict(found.get("constructs") or {}), resolved)
    merged = dict(found)
    merged["constructs"] = constructs
    return _freeze(merged)


def verify() -> bool:
    """Verify every profile against the seal (the reference's ``verify!``)."""
    for locale in locales():
        _load_profile(locale)
    return True


def canonical_json(value) -> str:
    """The canonical JSON of a profile variant — compact separators, keys
    sorted recursively. The punctuation vectors carry this value's sha256;
    the digest is language-neutral (verified against the reference's Ruby
    and Rust serializers)."""
    def thaw(node):
        if isinstance(node, types.MappingProxyType):
            return {k: thaw(v) for k, v in node.items()}
        if isinstance(node, dict):
            return {k: thaw(v) for k, v in node.items()}
        if isinstance(node, (list, tuple)):
            return [thaw(v) for v in node]
        return node

    return json.dumps(thaw(value), ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def profile_digest(value) -> str:
    """The digest the vectors carry: sha256 of the canonical JSON."""
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()

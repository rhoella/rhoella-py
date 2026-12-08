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
import types
from pathlib import Path

from . import cldr as _cldr_pkg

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


_manifest: dict | None = None
_profiles: dict[str, types.MappingProxyType] = {}


def _family_manifest() -> dict:
    global _manifest
    if _manifest is None:
        path = _DATA_DIR / "manifest.json"
        try:
            raw = path.read_text(encoding="utf-8")
        except FileNotFoundError as exc:
            raise PunctuationError(
                f"the punctuation family manifest is missing at {path} — reinstall the package"
            ) from exc
        _manifest = json.loads(raw)
        if _manifest.get("schema") != SCHEMA:
            raise PunctuationError(
                f"the punctuation family manifest carries schema {_manifest.get('schema')!r}, not {SCHEMA!r}"
            )
    return _manifest


def _load_profile(locale: str) -> types.MappingProxyType:
    cached = _profiles.get(locale)
    if cached is not None:
        return cached
    entry = _family_manifest().get("profiles", {}).get(locale)
    if entry is None:
        raise PunctuationError(f"profile {locale!r} is not in the seal")
    path = _DATA_DIR / entry["file"]
    raw = path.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if actual != entry.get("sha256"):
        raise PunctuationError(
            f"checksum mismatch for {entry['file']!r}: expected {entry.get('sha256')}, "
            f"got {actual} — the sealed profile was modified"
        )
    data = json.loads(raw.decode("utf-8"))
    _validate(data, locale)
    frozen = _freeze(data)
    _profiles[locale] = frozen
    return frozen


def _validate(data: dict, locale: str) -> None:
    if data.get("schema") != SCHEMA:
        raise PunctuationError(f"profile {locale!r} does not carry schema {SCHEMA!r}")
    if data.get("locale") != locale:
        raise PunctuationError(f"profile {locale!r} does not name its own locale")
    variants = data.get("variants")
    if not isinstance(variants, dict) or not variants:
        raise PunctuationError(f"profile {locale!r} carries no variants")
    fallback = data.get("default_variant")
    if fallback not in variants:
        raise PunctuationError(
            f"profile {locale!r} names default variant {fallback!r}, which it does not carry"
        )
    for name, variant in variants.items():
        constructs = (variant or {}).get("constructs") or {}
        missing = [c for c in CONSTRUCTS if c not in constructs]
        extra = [c for c in constructs if c not in CONSTRUCTS]
        if missing or extra:
            raise PunctuationError(
                f"variant {locale}/{name} must carry exactly the construct inventory "
                f"(missing: {missing!r}, unknown: {extra!r})"
            )


def _freeze(value):
    if isinstance(value, dict):
        return types.MappingProxyType({k: _freeze(v) for k, v in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(v) for v in value)
    return value


def _aliases() -> dict[str, str]:
    aliases: dict[str, str] = {}
    for locale in _family_manifest().get("profiles", {}):
        for tag in _load_profile(locale).get("aliases", ()):
            aliases[tag] = locale
    return aliases


def _resolve(locale: str) -> str | None:
    tags = locale.replace("_", "-").split("-")
    aliases: dict[str, str] | None = None
    while tags:
        candidate = "-".join(tags)
        if candidate in _family_manifest().get("profiles", {}):
            return candidate
        if aliases is None:
            aliases = _aliases()
        if candidate in aliases:
            return aliases[candidate]
        tags.pop()
    return None


def _resolved(locale: str) -> str:
    hit = _resolve(locale)
    if hit is None:
        available = ", ".join(_family_manifest().get("profiles", {}))
        raise PunctuationError(
            f"no punctuation profile for locale {locale!r} (profiles carry: {available})"
        )
    return hit


def locales() -> list[str]:
    """The profile set, in manifest order."""
    return list(_family_manifest().get("profiles", {}))


def variants(locale: str) -> list[str]:
    """The traditions a locale carries, in profile order."""
    return list(_load_profile(_resolved(locale)).get("variants", {}))


def profile(locale: str, variant: str | None = None) -> types.MappingProxyType:
    """The profile for a locale and optional variant — the locale's
    default variant by default. Config data only; the renderer realizes
    the text. The returned mapping is immutable, like the reference's
    deep-frozen hash."""
    key = _resolved(locale)
    data = _load_profile(key)
    variants_ = data.get("variants", {})
    name = variant if variant is not None else data.get("default_variant")
    if name not in variants_:
        raise PunctuationError(
            f"no punctuation variant {name!r} for {key!r} "
            f"(carries: {', '.join(variants_)})"
        )
    return variants_[name]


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

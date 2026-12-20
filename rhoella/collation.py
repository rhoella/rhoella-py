"""The UCA collation surface (rhoella#38) — the Rust core via PyO3
(rhoella#31: one engine, four bindings). Without the native module the
surface fails LOUD naming the build.
"""
from __future__ import annotations

import json

_OPTION_KEYS = {"strength", "case_first", "case_level", "numeric", "ignore_punctuation"}


def _options_json(options):
    if options is None:
        return None
    unknown = set(options) - _OPTION_KEYS
    if unknown:
        raise ValueError(f"unknown collation option(s): {', '.join(sorted(unknown))}")
    return json.dumps(options)


def _native():
    try:
        from . import _native as native
    except ImportError as exc:
        raise RuntimeError(
            "the rhoella native module is not built — build it with "
            "`maturin develop` from rust/") from exc
    return native


def set_cldr_data_dir(path: str) -> None:
    """Point the core's CLDR loader at a sealed package directory."""
    _native().set_cldr_data_dir(path)


def collation_sort_key(input: str, locale: str | None = None,
                       options: dict | None = None) -> bytes:
    """The UCA sort key bytes for one string under the locale's
    collation (root when ``locale`` is None) — the sealed tailoring
    resolved through the subtag ladder — and the runtime options
    (rhoella/rhoella#270: strength, case_first, case_level, numeric,
    ignore_punctuation). With no options the key is the pre-options
    encoding; with options the fixed-width v2 encoding."""
    native = _native()
    if options is None:
        return bytes(native.collation_sort_key(input, locale))
    return bytes(native.collation_sort_key_with(input, locale, _options_json(options)))


def collation_compare(a: str, b: str, locale: str | None = None,
                      options: dict | None = None) -> int:
    """Byte-level collation of two strings: -1 / 0 / 1 under the
    locale's collation (root when ``locale`` is None) and the runtime
    options."""
    native = _native()
    if options is None:
        return native.collation_compare(a, b, locale)
    return native.collation_compare_with(a, b, locale, _options_json(options))


def collation_search(haystack: str, needle: str, locale: str | None = None,
                     options: dict | None = None) -> tuple[int, int] | None:
    """Collation-based substring search (rhoella/rhoella#270): the first
    match of ``needle`` in ``haystack`` under the options — (start, end)
    as code-point offsets (end exclusive), or None. An empty needle has
    no match."""
    found = _native().collation_search(haystack, needle, locale, _options_json(options))
    return None if found is None else (int(found[0]), int(found[1]))

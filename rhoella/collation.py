"""The UCA collation surface (rhoella#38) — the Rust core via PyO3
(rhoella#31: one engine, four bindings). Without the native module the
surface fails LOUD naming the build.
"""
from __future__ import annotations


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


def collation_sort_key(input: str, locale: str | None = None) -> bytes:
    """The UCA sort key bytes for one string under the locale's
    collation (root when `locale` is None) — the sealed tailoring
    resolved through the subtag ladder."""
    return bytes(_native().collation_sort_key(input, locale))


def collation_compare(a: str, b: str, locale: str | None = None) -> int:
    """Byte-level collation of two strings: -1 / 0 / 1 under the
    locale's collation (root when `locale` is None)."""
    return _native().collation_compare(a, b, locale)

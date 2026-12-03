"""The number profile surface (docs/number-profiles/SPEC.md) — the Rust
core via PyO3 (rhoella#31: one engine, four bindings). The native
extension (rhoella._native, built by maturin) IS the engine; without it
the surface fails LOUD naming the build.

DEPRECATED (rhoella#36): number rendering lives in plurimath; rhoella
keeps the CLDR number config (rhoella.number_format). Removed in a later
release."""

import warnings

try:  # the wheel layout: rhoella._native
    from . import _native as _core
except ImportError:
    try:  # the maturin-develop layout: top-level _native
        import _native as _core
    except ImportError as exc:  # pragma: no cover
        raise ImportError(
            "the rhoella native core is not built — run `maturin develop "
            "--release` in rust/"
        ) from exc

_DEPRECATION_NOTICE = (
    "rhoella: {surface} is deprecated (rhoella#36) — numbers render in "
    "plurimath; rhoella keeps the CLDR number config "
    "(rhoella.number_format). It will be removed in a later release."
)


def _warn_deprecated(surface):
    warnings.warn(
        _DEPRECATION_NOTICE.format(surface=surface),
        DeprecationWarning,
        stacklevel=3,
    )


def set_profiles_data_dir(path):
    """Point the core's profile loader at a profile directory.
    Deprecated (rhoella#36)."""
    _warn_deprecated("rhoella.number_profiles.set_profiles_data_dir")
    _core.set_profiles_data_dir(path)


def render_number(value, profile="base", format=None, lang="en"):
    """Render a number under a profile: the audited metanorma
    vocabulary (rhoella#30), computed by the Rust core.
    Deprecated (rhoella#36)."""
    _warn_deprecated("rhoella.number_profiles.render_number")
    return _core.render_number(value, profile, format, lang)

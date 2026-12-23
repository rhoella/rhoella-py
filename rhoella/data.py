"""The read-only DATA layer (the Context architecture, owner ruling
2026-12-23): global read-only content CAN be shared. Everything here is
loaded once and read by every caller — the attached reader, the sealed
manifests, the parsed artifacts (checksum-verified against the seal) and
the derived locale indexes — and resets only when the source changes
(set_cldr_data / clear_cldr_data).

The state compiled FROM this data (RBNF rule groups) lives in
./context.py: a separate layer, so a source change drops the compiled
state together with the data it was built from. Per-call state never
lives at module level.
"""
from __future__ import annotations

from typing import Any, Callable

Reader = Callable[[str], str]


class Data:
    """The process-wide read-only data layer."""

    reader: Reader | None = None
    manifest: dict | None = None
    artifacts: dict[str, Any] = {}
    indexes: dict[str, list[str]] = {}
    punctuation_manifest: dict | None = None
    profiles: dict[str, Any] = {}

    @classmethod
    def reset(cls) -> None:
        """Drop every loaded value: the source changed, so nothing read
        from the previous one may survive. The caller re-attaches (or
        detaches) the reader."""
        cls.manifest = None
        cls.artifacts.clear()
        cls.indexes.clear()
        cls.punctuation_manifest = None
        cls.profiles.clear()

    @classmethod
    def index(cls, name: str, loader: Callable[[], list[str]]) -> list[str]:
        """Read-through memo for one derived locale index: computed once
        per source, then the same list object is returned to every
        caller (treat it as read-only)."""
        value = cls.indexes.get(name)
        if value is None:
            value = loader()
            cls.indexes[name] = value
        return value

"""The compiled CONTEXT layer (the Context architecture, owner ruling
2026-12-23): context information is NOT shared unless explicitly useful
and safe. The values here are COMPILED FROM the read-only data in
./data.py — an RBNF rule group is a parsed, linked object graph, not
content. A process-wide cache of compiled objects is safe under the GIL,
so this is an explicit layer with its own reset rather than scattered
module globals: set_cldr_data drops it with the data it was compiled
from. Per-call state never lives here.
"""
from __future__ import annotations

from typing import Any


class Context:
    """The process-wide compiled-state layer."""

    # Compiled RBNF rule groups, keyed (locale, group_name).
    groups: dict[tuple[str, str], Any] = {}

    @classmethod
    def reset(cls) -> None:
        """Drop every compiled value: the data it was compiled from is
        gone, so a surviving group would serve the previous source."""
        cls.groups.clear()

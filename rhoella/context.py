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

    # Compiled segmentation rulesets, keyed (kind, resolved_locale) —
    # the rules and property tables compiled over the sealed artifacts
    # (rhoella/rhoella#442): one entry per break kind and locale
    # override section.
    segmentation: dict[tuple[str, str | None], Any] = {}

    # The transform engine's compiled state (rhoella/rhoella#445): the
    # compiled transforms keyed (transform_id, direction), the record
    # index, the case-insensitive alias map, the shared Unicode
    # properties resolver and the small derived tables (NFD composer,
    # kana composition). Cleared with the data it was compiled from.
    transforms: dict[str, Any] = {}

    # The unit-conversion caches (rhoella/rhoella#445): parsed unit ids
    # and dimension vectors, the factor-expression table, the prefix
    # order, the quantity and base-unit indexes.
    unit_conversion: dict[str, Any] = {}

    # The Unicode normalization memo (rhoella/rhoella#470): the parsed
    # compatibility-decomposition table, the Full_Composition_Exclusion
    # set and the derived canonical composition table, read from the
    # sealed normalization.json artifact (rhoella-cldr 0.2.57).
    normalization: dict[str, Any] = {}

    # The case-mapping lookup tables (rhoella/rhoella#495, #496): the
    # parsed integer-keyed simple/special/fold maps and Unicode property
    # ranges compiled from the sealed casing.json and
    # unicode-properties.json artifacts (rhoella-cldr 0.2.58). Cleared
    # with the data it was compiled from.
    case_map: dict[str, Any] = {}

    @classmethod
    def reset(cls) -> None:
        """Drop every compiled value: the data it was compiled from is
        gone, so a surviving group would serve the previous source."""
        cls.groups.clear()
        cls.segmentation.clear()
        cls.transforms.clear()
        cls.unit_conversion.clear()
        cls.normalization.clear()
        cls.case_map.clear()

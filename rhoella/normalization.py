"""Unicode normalization (NFC, NFD, NFKC, NFKD) over the baked UCD 18.0.0
tables (rhoella/rhoella#470).

The Ruby reference evaluates the four predefined transform operations
on every Ractor over the same baked tables — never the host normalizer,
whose Unicode version follows the runtime (Ruby 4.0 embeds Unicode 17,
Python 3.10's unicodedata is Unicode 13.0). The Python leg mirrors it:

- the canonical decomposition and combining-class tables are the baked
  ``normalization_data.py`` (generated from the reference's
  ``collation_nfd.rb`` by ``tools/gen_normalization_data.rb``: 2,081
  full canonical decompositions, 1,002 nonzero combining classes);
- the compatibility decompositions (3,901 raw one-step entries) and the
  Full_Composition_Exclusion set (1,120 code points) come from the
  sealed ``normalization.json`` artifact of rhoella-cldr 0.2.57
  (``Cldr.normalization``).

The algorithms follow the reference's ``worker_nfd`` / ``worker_nfc`` /
``worker_nfkd`` / ``worker_nfkc``: recursive decomposition (Hangul
syllables decompose algorithmically: L + V [+ T]), stable canonical
ordering by combining class, and canonical composition (Hangul composed
algorithmically; composites in the exclusion set never compose, and an
excluded code point never shadows a composable one that shares its
decomposition — U+212B vs U+00C5). NFD needs only the code constants;
NFC, NFKC and NFKD read ``normalization.json`` and raise the loud
``CldrError`` when the sealed package is absent (the reference's
behavior).

The parsed compatibility, exclusion and composition tables are
memoized in the Context layer (``Context.normalization``, cleared by
``Context.reset`` together with the data source change).
"""
from __future__ import annotations

from . import cldr as _cldr
from .context import Context
from .normalization_data import CANONICAL_COMBINING_CLASSES, NFD_DECOMPOSITIONS

# A defensive depth bound: the sealed artifact is acyclic (the bake
# verifies it) and the canonical table is fully expanded.
COMPAT_DEPTH_LIMIT = 32

# Hangul syllables decompose / compose algorithmically (UAX #15).
_HANGUL_S_BASE = 0xAC00
_HANGUL_S_END = 0xD7A3
_HANGUL_L_BASE = 0x1100
_HANGUL_L_END = 0x1112
_HANGUL_V_BASE = 0x1161
_HANGUL_V_END = 0x1175
_HANGUL_T_BASE = 0x11A7
_HANGUL_T_END = 0x11C2


def _unsupported(message: str) -> Exception:
    # The reference raises UnsupportedTransformError (rhoella.transforms);
    # imported lazily because transforms imports this module.
    from .transforms import UnsupportedTransformError

    return UnsupportedTransformError(message)


def _memo(store, key, compute):
    if key not in store:
        store[key] = compute()
    return store[key]


def _parse_code_point(token: str) -> int:
    """``"U+XXXX"`` → Integer (the UCD code point spelling the baked
    artifacts use)."""
    return int(token.removeprefix("U+"), 16)


def nfd_entries():
    """The canonical decomposition entries, sorted by code point
    (``(cp, (targets...))``) — the table the composition table and the
    kana compositions derive from."""
    return NFD_DECOMPOSITIONS.items()


def nfd_of(cp: int) -> tuple[int, ...] | None:
    """The full canonical decomposition of ``cp`` (the baked table), or
    None when the code point decomposes to itself."""
    return NFD_DECOMPOSITIONS.get(cp)


def _compatibility_decompositions() -> dict[int, tuple[int, ...]]:
    def build():
        raw = _cldr.normalization().get("compatibility_decompositions") or {}
        return {
            _parse_code_point(cp): tuple(_parse_code_point(t) for t in targets)
            for cp, targets in raw.items()
        }

    return _memo(Context.normalization, "compat", build)


def _composition_exclusions() -> frozenset[int]:
    def build():
        raw = _cldr.normalization().get("composition_exclusions") or []
        return frozenset(_parse_code_point(t) for t in raw)

    return _memo(Context.normalization, "exclusions", build)


def _compose_table() -> dict[tuple[int, int], int]:
    """The canonical composition table (primary composites, UAX #15):
    derived from the baked NFD tables ([a, b] → composite). The
    singleton, non-starter and Full_Composition_Exclusion composites
    are excluded: the singleton and non-starter shapes drop out of the
    derivation and the exclusions (normalization.json) are skipped here,
    so an excluded code point never shadows a composable one that
    shares its decomposition (U+212B ANGSTROM SIGN vs U+00C5: both
    expand to 0041 030A; only U+00C5 composes)."""

    def build():
        dec = NFD_DECOMPOSITIONS
        ccc = CANONICAL_COMBINING_CLASSES
        excluded = _composition_exclusions()
        by_seq = {}
        for cp, d in dec.items():
            if cp in excluded:
                continue
            if len(d) > 1:
                by_seq[d] = cp
        table = {}
        for cp, d in dec.items():
            if cp in excluded:
                continue
            if len(d) < 2:
                continue
            if ccc.get(d[0], 0) > 0:
                continue
            if len(d) == 2:
                table[(d[0], d[1])] = cp
            else:
                prefix = by_seq.get(d[:-1])
                if prefix is not None:
                    table[(prefix, d[-1])] = cp
        return table

    return _memo(Context.normalization, "compose", build)


def _decompose_cp(out: list[int], cp: int) -> None:
    if _HANGUL_S_BASE <= cp <= _HANGUL_S_END:
        index = cp - _HANGUL_S_BASE
        t = index % 28
        out.append(_HANGUL_L_BASE + index // 588)
        out.append(_HANGUL_V_BASE + (index % 588) // 28)
        if t > 0:
            out.append(_HANGUL_T_BASE + t)
    else:
        d = NFD_DECOMPOSITIONS.get(cp)
        if d is not None:
            out.extend(d)
        else:
            out.append(cp)


def _canonical_order(out: list[int]) -> None:
    """UAX #15 canonical ordering: stable sort of each run of
    non-starters by combining class."""
    ccc = CANONICAL_COMBINING_CLASSES
    i = 1
    n = len(out)
    while i < n:
        cls = ccc.get(out[i], 0)
        if cls > 0:
            j = i - 1
            while j >= 0:
                prev = ccc.get(out[j], 0)
                if prev == 0 or prev <= cls:
                    break
                out[j], out[j + 1] = out[j + 1], out[j]
                j -= 1
        i += 1


def _decompose_compat_cp(out: list[int], cp: int, compat: dict, depth: int) -> None:
    if depth >= COMPAT_DEPTH_LIMIT:
        raise _unsupported(f"compatibility decomposition cycle at U+{cp:04X}")
    d = compat.get(cp)
    if d is not None:
        # A compatibility entry: expand through the compatibility table
        # again (compat targets may re-enter compatibility or canonical
        # decompositions).
        for c in d:
            _decompose_compat_cp(out, c, compat, depth + 1)
    elif _HANGUL_S_BASE <= cp <= _HANGUL_S_END:
        _decompose_cp(out, cp)
    else:
        d = NFD_DECOMPOSITIONS.get(cp)
        if d is not None:
            # A canonical decomposition: its targets are expanded through
            # the compatibility table too — a canonical target can carry
            # a compatibility decomposition of its own (U+0385 → U+00A8
            # U+0301, and U+00A8 → SPACE U+0308 under NFKD).
            for c in d:
                _decompose_compat_cp(out, c, compat, depth + 1)
        else:
            out.append(cp)


def nfd(cps) -> list[int]:
    out: list[int] = []
    for cp in cps:
        _decompose_cp(out, cp)
    _canonical_order(out)
    return out


def nfkd(cps) -> list[int]:
    compat = _compatibility_decompositions()
    out: list[int] = []
    for cp in cps:
        _decompose_compat_cp(out, cp, compat, 0)
    _canonical_order(out)
    return out


def _compose_cps(decomposed) -> list[int]:
    """UAX #15 canonical composition over a canonically ordered
    decomposition: Hangul algorithmically, the rest from the derived
    composition table, skipping the Full_Composition_Exclusion
    composites."""
    ccc = CANONICAL_COMBINING_CLASSES
    table = _compose_table()
    excluded = _composition_exclusions()
    out: list[int] = []
    starter = None
    last_ccc = 0
    for cp in decomposed:
        # Hangul composition (L + V → LV, LV + T → LVT)
        if (starter is not None and last_ccc == 0
                and _HANGUL_V_BASE <= cp <= _HANGUL_V_END
                and _HANGUL_L_BASE <= out[starter] <= _HANGUL_L_END):
            l = out[starter] - _HANGUL_L_BASE
            out[starter] = (_HANGUL_S_BASE
                            + ((l * 21) + (cp - _HANGUL_V_BASE)) * 28)
            continue
        if (starter is not None and last_ccc == 0
                and _HANGUL_T_BASE + 1 <= cp <= _HANGUL_T_END
                and _HANGUL_S_BASE <= out[starter] <= _HANGUL_S_END
                and (out[starter] - _HANGUL_S_BASE) % 28 == 0):
            out[starter] += cp - _HANGUL_T_BASE
            continue
        cls = ccc.get(cp, 0)
        if starter is not None and (last_ccc == 0 or last_ccc < cls):
            comp = table.get((out[starter], cp))
            if comp is not None and comp in excluded:
                comp = None
            if comp is not None:
                out[starter] = comp
                continue
        out.append(cp)
        if cls == 0:
            starter = len(out) - 1
            last_ccc = 0
        else:
            last_ccc = cls
    return out


def nfc(cps) -> list[int]:
    return _compose_cps(nfd(cps))


def nfkc(cps) -> list[int]:
    return _compose_cps(nfkd(cps))


def normalize(op: str, cps) -> list[int]:
    """Apply one of the four Unicode normalization forms to a code point
    slice: ``op`` is ``"nfc"``, ``"nfd"``, ``"nfkc"`` or ``"nfkd"``."""
    if op == "nfd":
        return nfd(cps)
    if op == "nfc":
        return nfc(cps)
    if op == "nfkd":
        return nfkd(cps)
    if op == "nfkc":
        return nfkc(cps)
    raise _unsupported(f"unknown normalization {op!r}")

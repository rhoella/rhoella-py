"""Cross-leg public surface parity matrix (rhoella/rhoella-rs#127).

``testsuite/surfaces.json`` (rhoella-testsuite v0.1.20) records every
public surface and the name each leg exports it under. This test diffs
the Python package's exported functions against the matrix's ``python``
column — a surface added to or removed from the package without
regenerating the matrix fails here, loudly naming the functions.

    python3 test_surface_parity.py
"""

import inspect
import json
import os

import rhoella

ROOT = os.path.dirname(os.path.abspath(__file__))

with open(os.path.join(ROOT, "testsuite", "surfaces.json"), encoding="utf-8") as handle:
    matrix = json.load(handle)

rows = matrix["surfaces"]
ids = [row["id"] for row in rows]
assert len(ids) == len(set(ids)), "surface ids are unique"
assert matrix["legs"] == ["ruby", "rust", "ts", "python", "wasm"]

skip = {"dataclass", "field"}
actual = sorted(
    name
    for name in dir(rhoella)
    if not name.startswith("_")
    and name not in skip
    and (
        inspect.isfunction(getattr(rhoella, name))
        or inspect.isbuiltin(getattr(rhoella, name))
        or type(getattr(rhoella, name)).__name__ == "builtin_function_or_method"
    )
)
expected = sorted(row["python"] for row in rows if row["python"])
missing = [name for name in expected if name not in actual]
extra = [name for name in actual if name not in expected]
assert not missing and not extra, (
    "python surface differs from testsuite/surfaces.json: "
    f"missing {missing}, extra {extra}"
)

shared = sum(
    1 for row in rows if row["ruby"] and row["rust"] and row["ts"] and row["python"]
)
assert shared >= 100, f"shared four-leg surfaces: {shared}"

print(
    f"surface parity: python exports {len(actual)} functions matching "
    f"testsuite/surfaces.json ({len(rows)} surfaces, {shared} shared by four legs)"
)

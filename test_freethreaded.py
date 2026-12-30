"""Free-threaded CPython (rhoella/rhoella-py#106): the PyO3 extension
declares Py_MOD_GIL_NOT_USED (``#[pymodule(gil_used = false)]``) and its
calls run truly in parallel on a free-threaded interpreter (3.14t+,
PyO3 0.30's free-threaded floor).

On a standard GIL build the script prints a skip and exits 0 — the GIL
release contract is test_gil.py's. On a free-threaded build it checks:

1. importing rhoella._native leaves the GIL disabled
   (``sys._is_gil_enabled()`` is False — verify_gil());
2. two concurrent heavy native calls finish in parallel: the best wall
   time of the pair is well under the serial sum (best of several pairs,
   so a noisy runner does not read as serialized). A runner that cannot
   run two CPU-bound pure-Python threads in parallel either (single-core
   or CPU-quota-limited) skips this check.

Run from the repository root:  python3 test_freethreaded.py
"""
import os
import sys
import sysconfig
import threading
import time
from pathlib import Path

if not sysconfig.get_config_var("Py_GIL_DISABLED"):
    print("skip: standard GIL build (test_gil.py covers the GIL release)")
    raise SystemExit(0)

ROOT = Path(__file__).resolve().parent

import rhoella  # noqa: E402
from rhoella import collation_sort_key, set_cldr_data_dir  # noqa: E402

set_cldr_data_dir(str(ROOT / "fixtures" / "cldr"))


def verify_gil():
    """The extension must not have re-enabled the GIL: a C extension
    without Py_MOD_GIL_NOT_USED turns the GIL back on at import."""
    assert getattr(rhoella, "_native", None) is not None, (
        "the native module is missing")
    assert not sys._is_gil_enabled(), (
        "the GIL is enabled after importing rhoella._native: the module "
        "must declare Py_MOD_GIL_NOT_USED (#[pymodule(gil_used = false)])")


verify_gil()

if (os.cpu_count() or 1) < 2:
    print("skip: needs at least two CPUs to observe the parallel overlap")
    raise SystemExit(0)


def pair_time(target):
    """Wall time of two concurrent runs of target() (result asserted by
    the caller); the best of several pairs is the parallel measurement."""
    threads = [threading.Thread(target=target) for _ in range(2)]
    t0 = time.perf_counter()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return time.perf_counter() - t0


def spin(n):
    total = 0
    for i in range(n):
        total += i
    return total


# Calibrate whether this machine actually runs two CPU-bound Python threads
# in parallel (free-threaded CPython without the GIL). A single-core or
# CPU-quota-limited runner cannot show parallel speedup; the native overlap
# check is skipped there (the GIL-disabled check above still applies).
n = 200_000
while True:
    t0 = time.perf_counter()
    spin(n)
    if time.perf_counter() - t0 >= 0.05:
        break
    n *= 2
def serial_pair():
    t0 = time.perf_counter()
    spin(n)
    spin(n)
    return time.perf_counter() - t0


serial_py = min(serial_pair() for _ in range(2))
parallel_py = min(pair_time(lambda: spin(n)) for _ in range(3))
if parallel_py > serial_py * 0.85:
    print(
        "skip: this runner does not run two CPU-bound Python threads in "
        f"parallel (serial {serial_py:.3f}s, parallel {parallel_py:.3f}s); "
        "the GIL-disabled check passed")
    raise SystemExit(0)

BASE = "Straße ÄÖÜ café naïve résumé 日本語 한국어 "
work = BASE * 2000
single = 0.0
for _ in range(6):
    collation_sort_key(BASE, "ja")
    t0 = time.perf_counter()
    expected = collation_sort_key(work, "ja")
    single = time.perf_counter() - t0
    if single >= 0.2:
        break
    work += work
assert single >= 0.05, (
    f"the sort-key call is too fast to observe the parallel overlap ({single:.3f}s)")
for _ in range(2):
    t0 = time.perf_counter()
    assert collation_sort_key(work, "ja") == expected
    single = min(single, time.perf_counter() - t0)

results = {}


def heavy(name):
    results[name] = collation_sort_key(work, "ja")


def heavy_pair():
    results.clear()
    names = ("a", "b")
    threads = [threading.Thread(target=heavy, args=(name,)) for name in names]
    t0 = time.perf_counter()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    elapsed = time.perf_counter() - t0
    assert results.get("a") == expected and results.get("b") == expected, (
        "the concurrent results differ")
    return elapsed


pair = min(heavy_pair() for _ in range(3))

# A GIL-held or otherwise serialized native call reads ~2x single on every
# pair; parallel calls read 1.0-1.2x when the runner is quiet and up to
# ~1.5x on a contended 3-vCPU macOS runner (observed), so 1.75x separates
# "parallel, noisy" from "serialized".
assert pair < single * 1.75, (
    "the two native calls did not run in parallel: best pair "
    f"{pair:.3f}s vs single {single:.3f}s (serial would be ~{single * 2:.3f}s)")

print(
    f"python free-threaded: GIL disabled after import; two concurrent "
    f"{single:.3f}s native calls finished in {pair:.3f}s wall "
    f"(serial ~{single * 2:.3f}s)")

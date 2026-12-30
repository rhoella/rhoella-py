"""GIL release (rhoella/rhoella-py#103): the PyO3 binding runs the
pure-Rust calls with the GIL released, so another Python thread keeps
running while a heavy native call is in flight.

The check is structural rather than a wall-clock race: a worker thread
enters a long `collation_sort_key` call; a helper thread (woken by an
event set just before the call) sleeps briefly and then runs a small
Python loop. If the GIL were held for the whole native call, the helper
could not run its Python code until the call returned — it would wake
late, after the worker finished. With the GIL released the helper runs
while the worker is still inside the call.

Run from the repository root:  python3 test_gil.py
"""
import os
import sysconfig
import threading
import time
from pathlib import Path

if sysconfig.get_config_var("Py_GIL_DISABLED"):
    # Free-threaded interpreter (rhoella/rhoella-py#106): there is no GIL to
    # release; test_freethreaded.py covers the no-GIL contract (GIL stays
    # disabled after import, concurrent native calls run in parallel).
    print("skip: free-threaded build (test_freethreaded.py covers the contract)")
    raise SystemExit(0)

from rhoella import collation_sort_key, set_cldr_data_dir

ROOT = Path(__file__).resolve().parent
set_cldr_data_dir(str(ROOT / "fixtures" / "cldr"))

if (os.cpu_count() or 1) < 2:
    print("skip: needs at least two CPUs to observe the overlap")
    raise SystemExit(0)

BASE = "Straße ÄÖÜ café naïve résumé 日本語 한국어 "

# Scale the input until one tailored sort key takes long enough that
# the worker is still inside the call when the helper wakes (>= 0.2 s).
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
    f"the sort-key call is too fast to observe the overlap ({single:.3f}s)")

started = threading.Event()
result = {}


def heavy():
    started.set()
    result["key"] = collation_sort_key(work, "ja")


worker = threading.Thread(target=heavy)
worker.start()
started.wait()
t0 = time.perf_counter()
time.sleep(0.02)
counter = 0
for i in range(20000):
    counter += i
helper_elapsed = time.perf_counter() - t0
overlapped = worker.is_alive()
worker.join()

assert result["key"] == expected, "the detached call result differs"
assert overlapped and helper_elapsed < single * 0.5, (
    "the GIL was held during the native call: the helper thread ran only "
    f"after the call finished (helper {helper_elapsed:.3f}s, call {single:.3f}s)")

print(
    f"python GIL release: the helper thread ran while the {single:.3f}s "
    f"native call was in flight (helper {helper_elapsed:.3f}s)")

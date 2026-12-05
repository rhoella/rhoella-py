"""Native Bundle parity (rhoella#31): the stateful PyO3 bundle against
the pure Python engine. Skips when the extension is not built."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
FIXTURES = ROOT / "fixtures" / "cldr"

try:
    from rhoella import _native
except ImportError:
    print("skip: rhoella._native is not built")
    raise SystemExit(0)

from rhoella import Bundle, load_cldr_data

_native.set_cldr_data_dir(str(FIXTURES))
load_cldr_data(FIXTURES)

source = "\n".join([
    "hello = Hello, { $name }!",
    "count = { $n -> [one] one thing *[other] { $n } things }",
    "foo = Faa",
    "    .bar = Bar",
])

native = _native.NativeBundle()
native.add_resource(source)
pure = Bundle().add_resource(source)

assert native.format("hello", json.dumps({"name": "X"}), None) == pure.format("hello", {"name": "X"})
assert native.format("count", json.dumps({"n": "1"}), None) == pure.format("count", {"n": "1"})
assert native.format("foo", None, "bar") == pure.format("foo", None, "bar")

routed = Bundle().add_resource(source)
assert routed.format("hello", {"name": "X"}) == pure.format("hello", {"name": "X"})
assert routed.format("count", {"n": "1"}) == pure.format("count", {"n": "1"})
assert routed.format("foo", None, "bar") == pure.format("foo", None, "bar")
print("native Bundle parity OK")

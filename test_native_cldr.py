"""Native CLDR parity (rhoella#31): the PyO3 binding's full CLDR surface
against the pure Python readers over the sealed fixtures. Skips cleanly
when the extension is not built.

Run from the repository root:  python3 test_native_cldr.py
"""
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

from rhoella import (calendar_symbols, display_name, list, load_cldr_data,
                     number_format, ordinal, plural_category, spellout,
                     unit_compound_pattern, unit_name, unit_pattern)

_native.set_cldr_data_dir(str(FIXTURES))
load_cldr_data(FIXTURES)

for locale in ("en", "fr", "de", "ja"):
    for n in (0, 1, 2, 5, 21, 100):
        assert _native.spellout(n, locale, "spellout-cardinal") == spellout(n, locale=locale), (locale, n)
        assert _native.ordinal(n, locale, "spellout-ordinal") == ordinal(n, locale=locale), (locale, n)
    assert json.loads(_native.calendar_symbols(locale)) == calendar_symbols(locale), locale
    assert _native.display_name("de", locale, "language") == display_name("de", locale=locale), locale
    assert json.loads(_native.number_format(locale)) == number_format(locale), locale

assert _native.plural_category("1", "ru", "cardinal") == plural_category("1", "ru")
assert _native.list(json.dumps(["a", "b", "c"]), "en", "and", "standard") == list(["a", "b", "c"])
assert _native.cldr_verify() is True

# The unit vocabulary: binding vs host routing (which itself dispatches
# to the binding), including a counted compound and the subtag ladder.
for unit in ("length-kilometer", "speed-kilometer-per-hour", "mass-kilogram"):
    for form in ("long", "short", "narrow"):
        assert _native.unit_name(unit, "be", form) == unit_name(unit, "be", form=form), (unit, form)
        for count in ("0", "1", "2", "5", "21", "1.5"):
            assert _native.unit_pattern(unit, count, "ru", form) == \
                unit_pattern(unit, count, locale="ru", form=form), (unit, count, form)
for compound in ("per", "times", "power2", "power3"):
    assert _native.unit_compound_pattern(compound, None, "de", "long") == \
        unit_compound_pattern(compound, locale="de"), compound
assert _native.unit_compound_pattern("power2", "1", "en-US", "long") == \
    unit_compound_pattern("power2", count="1"), "power2/1"
assert _native.unit_name("length-kilometer", "no", "long") is None, "no ladder"
print("native CLDR parity OK")

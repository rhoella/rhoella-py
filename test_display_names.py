"""Display-name parity (rhoella#39): the pure-Python CLDR reader's
display_name must match the Ruby reference exactly across the oracle
cases (fixtures/display-names-oracle.json) — languages, scripts,
territories, subtag locales, unknown codes/locales (None).

Run from the repository root:  python3 test_display_names.py
"""
import json
from pathlib import Path

from rhoella import display_name, set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "display-names-oracle.json").read_text())

checked = 0
for locale, kind, code, want in oracle["cases"]:
    got = display_name(code, locale, kind)
    assert got == want, f"display_name({code!r}, {locale}, {kind})"
    checked += 1
print(f"python display names: {checked} oracle cases match the reference")

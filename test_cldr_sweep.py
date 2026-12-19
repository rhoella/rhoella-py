"""The CLDR all-locales sweep (rhoella/rhoella#264): every locale
surface that takes a locale, over every one of the 96 baked locales —
the full record the Ruby reference returns must be reproduced exactly
(deep JSON equality). 2,976 cases (31 surfaces x 96 locales).

Run from the repository root:  python3 test_cldr_sweep.py
"""
import json
from pathlib import Path

import rhoella
from rhoella import set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

sweep = json.loads((ROOT / "fixtures" / "cldr" / "cldr-sweep.json").read_text(encoding="utf-8"))


def test_cldr_sweep():
    checked = 0
    for case in sweep["cases"]:
        fn = getattr(rhoella, case["surface"])
        got = fn(case["locale"])
        assert got == case["want"], (
            f"{case['surface']}({case['locale']!r}): {got!r} != {case['want']!r}"
        )
        checked += 1
    assert checked == len(sweep["cases"]) == len(sweep["surfaces"]) * 96
    print(
        f"python cldr sweep: {checked} cases "
        f"({len(sweep['surfaces'])} surfaces x 96 locales) match the reference"
    )


if __name__ == "__main__":
    test_cldr_sweep()

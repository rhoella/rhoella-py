"""List-pattern width parity (rhoella/rhoella#167): the pure readers
(and the native lane when the PyO3 addon is built) must match the Ruby
reference exactly across the oracle cases — every conjunction × style ×
item count across the script set, with the subtag-ladder fallback (the
", " join for a locale the package lacks) and the graceful variant
fallback (a locale lacking the variant falls to the base type).

Run from the repository root:  python3 test_list_styles.py
"""
import json
from pathlib import Path

from rhoella import list as rhoella_list
from rhoella import CldrError, set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "list-styles-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        got = rhoella_list(case["items"], locale=case["locale"],
                           conj=case["conj"], style=case["style"])
        assert got == case["want"], (
            f"{case['locale']}/{case['conj']}/{case['style']} "
            f"[{'|'.join(case['items'])}]: {got!r} != {case['want']!r}"
        )
        checked += 1
    assert checked > 500, f"oracle coverage collapsed: {checked}"


def test_the_laws():
    # The spelled-out laws: the ampersand short join, ja's corner comma
    # through its short form, the ", " ladder miss, and the loud
    # unknown style with its valid set.
    assert rhoella_list(["A", "B", "C"], locale="en-US", style="short") == "A, B, & C"
    assert rhoella_list(["A", "B", "C"], locale="ja", style="short") == "A、B、C"
    assert rhoella_list(["A", "B"], locale="ja", conj="or") == "AまたはB"
    assert rhoella_list(["A", "B"], locale="no", style="short") == "A, B"
    assert rhoella_list(["A", "B"], locale="no", style="narrow") == "A, B"
    try:
        rhoella_list(["A"], style="compact")
        raise AssertionError("the unknown style must be loud")
    except CldrError as err:
        assert str(err) == 'unknown list style "compact" (standard, short, narrow)', str(err)


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_list_styles: ok")

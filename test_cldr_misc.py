"""The cldr-misc-families parity (rhoella/rhoella#255-#259): the host
surface's exemplar_characters / context_transforms / context_transform /
character_labels / character_label / character_label_pattern /
typographic_names / typographic_name / locale_layout must match the Ruby
reference exactly across the oracle cases (3,681 rows).

Run from the repository root:  python3 test_cldr_misc.py
"""
import json
from pathlib import Path

from rhoella import (exemplar_characters, context_transforms, context_transform,
                     character_labels, character_label, character_label_pattern,
                     typographic_names, typographic_name, locale_layout,
                     set_cldr_data)

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "cldr-misc-oracle.json").read_text())


def test_oracle_cases():
    checked = 0
    for case in oracle["cases"]:
        kind = case["kind"]
        if kind == "layout":
            got = locale_layout(case["locale"])
        elif kind == "context_transforms":
            got = context_transforms(case["locale"])
        elif kind == "context_transform":
            got = context_transform(case["locale"], case["usage"], case["context"])
        elif kind == "character_labels":
            got = character_labels(case["locale"])
        elif kind == "character_label":
            got = character_label(case["locale"], case["key"])
        elif kind == "character_label_pattern":
            got = character_label_pattern(case["locale"], case["key"])
        elif kind == "typographic_names":
            got = typographic_names(case["locale"])
        elif kind == "typographic_name":
            got = typographic_name(case["locale"], case["code"])
        elif kind == "exemplar_characters":
            got = exemplar_characters(case["locale"])
        else:
            raise AssertionError(kind)
        assert got == case["want"], (kind, case.get("locale"), got)
        checked += 1
    assert checked == 3681


def test_the_laws():
    assert locale_layout("en") == {"character_order": "left-to-right",
                                   "line_order": "top-to-bottom"}
    assert locale_layout("ar")["character_order"] == "right-to-left"
    assert locale_layout("en-US") == locale_layout("en")
    assert locale_layout("xx") is None
    assert context_transform("fr", "languages", "ui_list_or_menu") == "titlecase-firstword"
    assert context_transforms("ja") == {}
    assert context_transform("ja", "languages", "stand_alone") is None
    assert context_transform("en", "languages", "bogus") is None
    assert character_label("en", "digits") == "digit"
    assert character_label("de", "digits") == "Ziffern"
    assert character_label_pattern("en", "strokes_count_one") == "{0} stroke"
    assert character_label("en", "bogus") is None
    assert character_labels("xx") is None
    assert typographic_name("en", "ital") == "italic"
    assert typographic_name("en", "ital-subtype-1") == "cursive"
    assert typographic_name("de", "ital") == "Kursivstellung"
    assert typographic_name("en", "bogus") is None
    assert typographic_names("xx") is None
    assert exemplar_characters("en")["exemplar_characters"] == \
        "[a b c d e f g h i j k l m n o p q r s t u v w x y z]"
    assert exemplar_characters("xx") is None


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_cldr_misc: ok")

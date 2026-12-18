"""The extension-surfaces parity (rhoella/rhoella#248-#251): the host
surface's locale_keywords / segmentations / sentence_suppressions /
unit_gender / unit_grammatical_pattern / emoji_derived_annotation /
emoji_derived_annotations must match the Ruby reference exactly across the
oracle cases (123 rows) plus the en segmentations record.

Run from the repository root:  python3 test_extensions.py
"""
import json
from pathlib import Path

from rhoella import (emoji_derived_annotation, emoji_derived_annotations,
                     locale_keywords, segmentations, sentence_suppressions,
                     unit_gender, unit_grammatical_pattern, set_cldr_data)

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "extensions-oracle.json").read_text())


def test_oracle_cases():
    assert segmentations("en") == oracle["segmentations"]
    checked = 0
    for case in oracle["cases"]:
        kind = case["kind"]
        if kind == "keywords":
            got = locale_keywords(case["locale"])
        elif kind == "segmentations":
            got = segmentations(case["locale"])
        elif kind == "sentence_suppressions":
            got = sentence_suppressions(case["locale"])
        elif kind == "unit_gender":
            got = unit_gender(case["unit"], case["locale"], case["form"])
        elif kind == "unit_grammatical":
            got = unit_grammatical_pattern(case["unit"], case["count"], case["locale"],
                                           case["form"], case["grammatical_case"])
        elif kind == "derived_count":
            map_ = emoji_derived_annotations(case["locale"])
            got = None if map_ is None else len(map_)
        elif kind == "derived_annotation":
            got = emoji_derived_annotation(case["emoji"], case["locale"])
        else:
            raise AssertionError(kind)
        assert got == case["want"], (kind, case.get("locale"), got)
        checked += 1
    assert checked == 123


def test_the_laws():
    assert locale_keywords("de-u-co-phonebk") == {"co": "phonebk"}
    assert locale_keywords("en-US-u-ca-gregory-nu-latn") == {"ca": "gregory", "nu": "latn"}
    assert locale_keywords("de-u-kr") == {"kr": True}
    assert locale_keywords("en") is None
    assert locale_keywords("en-x-u-foo") is None
    assert len(sentence_suppressions("en")) == 151
    assert sentence_suppressions("ja") is None
    assert segmentations("xx") is None
    assert unit_gender("length-kilometer", "de") == "masculine"
    assert unit_gender("duration-hour", "de") == "feminine"
    assert unit_gender("length-kilometer", "en") is None
    assert unit_grammatical_pattern("length-kilometer", "other", "de", grammatical_case="dative") == \
        "{0} Kilometern"
    assert unit_grammatical_pattern("length-kilometer", "other", "de", grammatical_case="nope") \
        is None
    assert len(emoji_derived_annotations("en")) == 2386
    assert len(emoji_derived_annotations("en-AU")) == 670
    assert emoji_derived_annotation("👋🏻", "en")["tts"] == ["waving hand: light skin tone"]
    assert emoji_derived_annotation("😀", "en") is None


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_extensions: ok")

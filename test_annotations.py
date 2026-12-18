"""The emoji-annotations parity (rhoella/rhoella#239): the host surface's
emoji_annotation / emoji_annotations must match the Ruby reference exactly
across the oracle cases (385 rows) — the 97 count rows and 288 annotation
rows — plus the whole en and en-AU maps.

Run from the repository root:  python3 test_annotations.py
"""
import json
from pathlib import Path

from rhoella import emoji_annotation, emoji_annotations, set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads((ROOT / "fixtures" / "cldr" / "annotations-oracle.json").read_text())


def test_oracle_cases():
    assert emoji_annotations("en") == oracle["en"]
    assert emoji_annotations("en-AU") == oracle["en_au"]
    checked = 0
    for case in oracle["cases"]:
        if case["kind"] == "count":
            got = emoji_annotations(case["locale"])
            if case["want"] is None:
                assert got is None, (case["locale"], got)
            else:
                assert got is not None and len(got) == case["want"], \
                    (case["locale"], None if got is None else len(got), case["want"])
        elif case["kind"] == "annotation":
            got = emoji_annotation(case["emoji"], case["locale"])
            assert got == case["want"], (case["emoji"], case["locale"], got)
        else:
            raise AssertionError(case["kind"])
        checked += 1
    assert checked == 385


def test_the_laws():
    assert len(emoji_annotations("en")) == 1975
    assert emoji_annotations("en")["😀"]["tts"] == ["grinning face"]
    assert emoji_annotations("en-US") == emoji_annotations("en")
    assert emoji_annotations("de-AT") == emoji_annotations("de")
    assert len(emoji_annotations("en-AU")) == 310
    assert emoji_annotation("😀", "en-AU") == emoji_annotation("😀", "en")
    assert emoji_annotation("😃", "en-AU") != emoji_annotation("😃", "en")
    assert emoji_annotation("👍", "en-US")["tts"] == ["thumbs up"]
    assert emoji_annotation("x", "en") is None
    assert emoji_annotations("xx") is None
    assert emoji_annotations("bo") is None
    assert emoji_annotations("nb-NO") is None
    assert emoji_annotation("😀", "nb-NO") is None


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_annotations: ok")

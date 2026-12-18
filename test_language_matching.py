"""The language-matching parity (rhoella/rhoella#233): the host surface's
language_match_distance / language_matching must match the Ruby reference
exactly across the oracle cases (2,601 rows) — the ordered pairs of the
51-locale probe set — plus the whole record.

Run from the repository root:  python3 test_language_matching.py
"""
import json
from pathlib import Path

from rhoella import language_match_distance, language_matching, set_cldr_data

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads(
    (ROOT / "fixtures" / "cldr" / "language-matching-oracle.json").read_text())


def test_oracle_cases():
    assert language_matching() == oracle["language_matching"]
    checked = 0
    for case in oracle["cases"]:
        got = language_match_distance(case["desired"], case["supported"])
        assert got == case["want"], (case["desired"], case["supported"], got)
        checked += 1
    assert checked == 2601


def test_the_laws():
    assert language_match_distance("en-AU", "en-GB") == 3
    assert language_match_distance("en-US", "en-GB") == 5
    assert language_match_distance("es-419", "es-AR") == 4
    assert language_match_distance("zh-Hant", "zh-Hans") == 54
    assert language_match_distance("nb", "no") == 1
    assert language_match_distance("ja-Hrkt", "ja-Jpan") == 5
    assert language_match_distance("ja-Jpan", "ja-Hrkt") == 50
    assert language_match_distance("und", "en") == 134
    assert language_match_distance("en-AU", "en-AU") == 0
    assert len(language_matching()["language_match"]) == 381


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_language_matching: ok")

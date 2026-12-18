"""The person-names parity (rhoella/rhoella#245): the host surface's
person_names / person_name_order / person_name_pattern must match the
Ruby reference exactly across the oracle cases (287 rows) plus the whole
en record.

Run from the repository root:  python3 test_person_names.py
"""
import json
from pathlib import Path

from rhoella import (person_name_order, person_name_pattern, person_names,
                     set_cldr_data)

ROOT = Path(__file__).resolve().parent
set_cldr_data(lambda path: (ROOT / "fixtures" / "cldr" / path).read_text(encoding="utf-8"))

oracle = json.loads(
    (ROOT / "fixtures" / "cldr" / "person-names-oracle.json").read_text())


def test_oracle_cases():
    assert person_names("en") == oracle["person_names_en"]
    checked = 0
    for case in oracle["cases"]:
        if case["kind"] == "names":
            got = person_names(case["locale"])
        elif case["kind"] == "order":
            got = person_name_order(case["locale"])
        elif case["kind"] == "pattern":
            opts = case["options"]
            got = person_name_pattern(
                case["locale"], order=opts.get("order"), length=opts.get("length"),
                usage=opts.get("usage"), formality=opts.get("formality"))
        else:
            raise AssertionError(case["kind"])
        assert got == case["want"], (case["kind"], case["locale"], got)
        checked += 1
    assert checked == 287


def test_the_laws():
    en = person_names("en")
    assert en["formality"] == "informal"
    assert en["length"] == "medium"
    assert en["initial"] == "{0}."
    assert en["personName"]["givenFirst"]["medium"]["referring"]["informal"] == \
        "{given-informal} {surname}"
    assert person_names("en-US") == en
    assert person_names("de-AT") == person_names("de")
    assert person_names("xx") is None
    assert person_name_order("en") == "givenFirst"
    assert person_name_order("ja") == "surnameFirst"
    assert person_name_order("xx") is None
    assert person_name_pattern("en") == "{given-informal} {surname}"
    assert person_name_pattern("en", order="givenFirst", length="short",
                               usage="addressing", formality="formal") == "{title} {surname}"
    assert person_name_pattern("en", usage="nope") is None
    assert person_name_pattern("xx") is None


if __name__ == "__main__":
    test_oracle_cases()
    test_the_laws()
    print("test_person_names: ok")

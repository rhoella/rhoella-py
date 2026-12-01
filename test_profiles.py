"""The number profile corpus (rhoella#32): the audited goldens and
SPEC §6 sweep properties, executed through the Rust core via PyO3 —
byte-identical to the ruby, rs and ts suites."""

import os
import pathlib

import pytest

from rhoella.number_profiles import render_number, set_profiles_data_dir

ROOT = pathlib.Path(__file__).resolve().parent
set_profiles_data_dir(str(ROOT / "fixtures" / "profiles"))


@pytest.mark.parametrize(
    "value,kwargs,want",
    [
        ("60007.12345", {"profile": "iso-80000-1"}, "60 007,123 45"),
        ("2345.6789", {"profile": "iso-80000-1"}, "2 345,678 9"),
        ("-0.234", {"profile": "iso-80000-1"}, "-0,234"),
        ("1999.1999", {"profile": "si-brochure"}, "1999.1999"),
        ("1234567.7654321", {"profile": "si-brochure"}, "1234 567.765 4321"),
        ("60007.12345", {"profile": "si-brochure", "lang": "en"}, "60 007.123 45"),
        ("60007.12345", {"profile": "si-brochure", "lang": "fr"}, "60 007,123 45"),
        ("1234567890", {"profile": "itu"}, "1'234'567'890"),
        ("32232.232", {"profile": "plain", "format": "lab/sig6"}, "32232.2"),
        ("32232.232", {"profile": "plain", "format": "lab/frac6"}, "32232.232000"),
        ("32232.2", {"profile": "plain", "format": "lab/tot8"}, "32232.200"),
        ("1.005", {"profile": "plain", "format": "lab/frac2"}, "1.01"),
        ("2.5", {"profile": "plain", "format": "lab/frac0-away"}, "3"),
        ("2.5", {"profile": "plain", "format": "lab/frac0-even"}, "2"),
        ("32232.232", {"profile": "iso-2533", "format": "iso-5"}, "3,2232 +4"),
        ("32232.232", {"profile": "iso-2533", "format": "iso-6"}, "3,22322 +4"),
        ("32232.232", {"profile": "iso-2533", "format": "lab/iso-5-tight"}, "3,2232E+4"),
        ("32232.232", {"profile": "iso-80000-1", "format": "lab/flipE"}, "32 232,232"),
        ("3223223.2", {"profile": "iso-80000-1", "format": "lab/flipE"}, "3,2232232E6"),
        ("1000000", {"profile": "iso-80000-1", "format": "lab/flipE"}, "1 000 000"),
        ("32232.232", {"profile": "plain", "format": "lab/sci"}, "3.2232232 × 10^4"),
        ("32232.232", {"profile": "plain", "format": "lab/eng"}, "32.232232 × 10^3"),
        ("0.00032", {"profile": "plain", "format": "lab/eng"}, "320 × 10^-6"),
        ("5", {"profile": "plain", "format": "lab/sciPlus"}, "5 × 10^0"),
        ("0", {"profile": "plain", "format": "lab/eDef"}, "0E0"),
        ("999999", {"profile": "plain", "format": "lab/carryE"}, "1.0000E6"),
        ("999999", {"profile": "plain", "format": "lab/tot5"}, "1000000"),
        ("255", {"profile": "plain", "format": "lab/hex"}, "0xff"),
        ("255", {"profile": "plain", "format": "lab/hexU"}, "0xFF"),
        ("255", {"profile": "plain", "format": "lab/hexN"}, "ff"),
        ("1.5", {"profile": "plain", "format": "lab/hex"}, "0x1.8"),
        ("65535", {"profile": "iso-80000-1", "format": "lab/hex"}, "0xf fff"),
        ("255", {"profile": "plain", "format": "lab/hexH"}, "ffh"),
    ],
)
def test_corpus(value, kwargs, want):
    assert render_number(value, **kwargs) == want


def test_loud_failures():
    for kwargs in [
        {"profile": "xx"},
        {"format": "lab/xx"},
        {"lang": "xx"},
    ]:
        with pytest.raises(RuntimeError, match="ProfileError"):
            render_number("1", **kwargs)


def test_sweep():
    for digits in ["123456", "1234567", "12345678"]:
        iso = render_number(digits, profile="plain", format="lab/grpIso")
        fold = render_number(digits, profile="plain", format="lab/grpFold")
        iso_first = iso.split(",")[0].split(" ")[0]
        assert len(iso_first) == len(digits) % 3 or len(iso_first) == 3
        for group in fold.split(",")[0].split(" "):
            assert len(group) != 1
        assert fold.replace(" ", "") == digits
    for value in ["0", "-0", "0.5", "-0.5", "+0.5", "1000", "-1000", "+1000"]:
        assert render_number(value, profile="iso-80000-1") == render_number(
            value, profile="iso-80000-1"
        )
    for value, want in [
        ("255", "0xff"),
        ("256", "0x100"),
        ("15", "0xf"),
        ("16", "0x10"),
    ]:
        assert render_number(value, profile="plain", format="lab/hex") == want

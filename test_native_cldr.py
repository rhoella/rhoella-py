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

from rhoella import (calendar_symbols, currency_name, currency_pattern, date_field_name,
                     date_pattern, date_skeleton, relative_date,
                     relative_time_pattern,
                     currency_symbol, delimiters, display_name, list,
                     load_cldr_data, number_format, ordinal, plural_category,
                     number_patterns, locale_display_pattern,
                     subdivision_names, subdivision_name,
                     plural_range, week_data, measurement_data, currency_fraction,
                     canonical_locale,
                     numbering_system, numbering_systems,
                     default_numbering_system, other_numbering_systems,
                     territory_containment, territory_contains,
                     territory_containers,
                     windows_zone, windows_zones, windows_zone_name,
                     subdivision_contains, subdivision_container,
                     subdivision_containment,
                     character_fallback, character_fallbacks,
                     language_matching, language_match_distance,
                     grammatical_data, grammatical_features,
                     grammatical_derivations, person_list_gender,
                     emoji_annotation, emoji_annotations,
                     bcp47_keywords, bcp47_keyword, subdivision_alias, zone_alias,
                     person_names, person_name_order, person_name_pattern,
                     locale_keywords, segmentations, sentence_suppressions,
                     unit_gender, unit_grammatical_pattern,
                     emoji_derived_annotation, emoji_derived_annotations,
                     calendar_preference, time_data,
                     day_period, day_period_rules,
                     unit_preferences, unit_preference,
                     parent_locale, collation_parent,
                     maximize_locale, minimize_locale,
                     rbnf_rulesets, spellout, unit_compound_pattern,
                     unit_name, unit_pattern, unit_sequence, duration_pattern,
                     coordinate_unit_name, coordinate_unit_pattern,
                     metazone_name, time_zone_exemplar_city, time_zone_formats,
                     time_zone_metazone, time_zone_name,
                     CldrError, UnsupportedRuleError)

# The routing table: every surface whose host export routes native must
# exist on the _NATIVE module under the name the guard calls. The PyO3
# module keeps snake_case names, but the assertion pins the contract —
# a missing binding here would mean the host export silently runs pure.
for surface in ("date_field_name", "relative_date", "relative_time_pattern",
                "date_pattern", "date_skeleton",
                "currency_name", "currency_symbol", "currency_pattern",
                "rbnf_rulesets", "delimiters", "unit_name", "unit_pattern",
                "unit_compound_pattern", "spellout", "ordinal",
                "calendar_symbols", "display_name", "number_symbols",
                "number_format", "plural_category", "list",
                "number_patterns", "locale_display_pattern",
                "subdivision_names", "subdivision_name",
                "unit_sequence", "duration_pattern", "coordinate_unit_name",
                "coordinate_unit_pattern", "spellout_decimal", "ordinal_decimal",
                "time_zone_name", "time_zone_exemplar_city", "metazone_name",
                "time_zone_formats", "time_zone_metazone", "plural_range",
                "week_data", "measurement_data", "currency_fraction",
                "calendar_preference",
                "time_data", "day_period_rules", "day_period",
                "unit_preferences", "unit_preference",
                "parent_locale", "collation_parent",
                "maximize_locale", "minimize_locale", "canonical_locale",
                "numbering_system", "numbering_systems",
                "default_numbering_system", "other_numbering_systems",
                "territory_containment", "territory_contains",
                "territory_containers",
                "windows_zone", "windows_zones", "windows_zone_name",
                "subdivision_contains", "subdivision_container",
                "subdivision_containment",
                "character_fallback", "character_fallbacks",
                "language_matching", "language_match_distance",
                "grammatical_data", "grammatical_features",
                "grammatical_derivations", "person_list_gender",
                "emoji_annotation", "emoji_annotations",
                "bcp47_keywords", "bcp47_keyword", "subdivision_alias", "zone_alias",
                "person_names", "person_name_order", "person_name_pattern",
                "locale_keywords", "segmentations", "sentence_suppressions",
                "unit_gender", "unit_grammatical_pattern",
                "emoji_derived_annotation", "emoji_derived_annotations"):
    assert hasattr(_native, surface), \
        f"the native routing table: {surface} is not on the _NATIVE module"

_native.set_cldr_data_dir(str(FIXTURES))
load_cldr_data(FIXTURES)

for locale in ("en", "fr", "de", "ja"):
    for n in (0, 1, 2, 5, 21, 100):
        assert _native.spellout(n, locale, "spellout-cardinal") == spellout(n, locale=locale), (locale, n)
        assert _native.ordinal(n, locale, "spellout-ordinal") == ordinal(n, locale=locale), (locale, n)
    assert json.loads(_native.calendar_symbols(locale, "gregorian")) == calendar_symbols(locale), locale
    assert json.loads(_native.calendar_symbols(locale, "hebrew")) == calendar_symbols(locale, "hebrew"), locale
    assert _native.display_name("de", locale, "language") == display_name("de", locale=locale), locale
    assert json.loads(_native.number_format(locale)) == number_format(locale), locale
    assert _native.time_zone_name("America/New_York", locale, "long", "generic") == \
        time_zone_name("America/New_York", locale), locale
    assert _native.time_zone_exemplar_city("America/New_York", locale) == \
        time_zone_exemplar_city("America/New_York", locale), locale

assert _native.metazone_name("America_Eastern", "en", "long", "generic") == \
    metazone_name("America_Eastern", "en")
assert json.loads(_native.time_zone_formats("en")) == time_zone_formats("en")
assert _native.time_zone_metazone("America/New_York") == time_zone_metazone("America/New_York")

assert _native.plural_category("1", "ru", "cardinal") == plural_category("1", "ru")
for locale in ("en", "ru", "pl", "ar", "bo", "xx"):
    for start, end in (("one", "other"), ("one", "one"), ("other", "one"), ("zero", "two")):
        assert _native.plural_range(start, end, locale) == plural_range(start, end, locale), \
            (locale, start, end)
    assert _native.plural_range("1", "2", locale) == plural_range(1, 2, locale), locale
for locale in ("en", "en-GB", "en-IN", "ar", "zh-Hant", "es-419", "eo", "xx"):
    value = _native.week_data(locale)
    assert (json.loads(value) if value is not None else None) == week_data(locale), locale
for locale in ("en", "en-GB", "en-001", "en-CA", "my", "fil", "fr", "zh-Hant", "xx"):
    value = _native.measurement_data(locale)
    assert (json.loads(value) if value is not None else None) == \
        measurement_data(locale), locale
for locale in ("iw", "sh-RS", "en-UK", "ru-SU", "en-SU", "uk-SU",
               "und-hepburn-heploc", "zh-cmn-Hans", "i-mingo", "EN-us",
               "en-scouse-fonipa", "Latn-US", "root", "und"):
    assert _native.canonical_locale(locale) == canonical_locale(locale), locale
for code in ("latn", "arab", "roman", "hans", "nope"):
    value = _native.numbering_system(code)
    assert (json.loads(value) if value is not None else None) == \
        numbering_system(code), code
assert json.loads(_native.numbering_systems()) == numbering_systems()
for locale in ("en", "zh", "ja", "bn", "fa", "mr", "my", "en-US",
               "zh-Hant-TW", "fr-FR", "xx"):
    assert _native.default_numbering_system(locale) == \
        default_numbering_system(locale), locale
    value = _native.other_numbering_systems(locale)
    assert (json.loads(value) if value is not None else None) == \
        other_numbering_systems(locale), locale
for code in ("001", "003", "005", "019", "021", "EU", "UN", "155", "QO", "US", "ZZ"):
    value = _native.territory_containment(code)
    assert (json.loads(value) if value is not None else None) == \
        territory_containment(code), code
    value = _native.territory_contains(code)
    assert (json.loads(value) if value is not None else None) == \
        territory_contains(code), code
    assert json.loads(_native.territory_containers(code)) == \
        territory_containers(code), code
for windows_id, territory in (("Eastern Standard Time", "001"),
                              ("Eastern Standard Time", "CA"),
                              ("Eastern Standard Time", "FR"),
                              ("UTC-11", "ZZ")):
    value = _native.windows_zone(windows_id, territory)
    assert (json.loads(value) if value is not None else None) == \
        windows_zone(windows_id, territory), windows_id
assert _native.windows_zone("Nope Standard Time", "001") is None
assert json.loads(_native.windows_zones()) == windows_zones()
for iana_id in ("America/New_York", "Europe/London", "Asia/Shanghai",
                "Etc/UTC", "Nope/Zone"):
    assert _native.windows_zone_name(iana_id) == windows_zone_name(iana_id), iana_id
for code in ("AD", "AZ", "aznx", "GB", "US", "ZZ", "usak", "Nope"):
    value = _native.subdivision_contains(code)
    assert (json.loads(value) if value is not None else None) == \
        subdivision_contains(code), code
    assert _native.subdivision_container(code) == \
        subdivision_container(code), code
assert json.loads(_native.subdivision_containment()) == subdivision_containment()
for code in ("U+00AD", "U+2015", "U+00A9", "U+20B5", "U+058F", "U+0000", "nope"):
    value = _native.character_fallback(code)
    assert (json.loads(value) if value is not None else None) == \
        character_fallback(code), code
assert json.loads(_native.character_fallbacks()) == character_fallbacks()
for desired, supported in (("en-AU", "en-GB"), ("en-US", "en-GB"),
                           ("zh-Hant", "zh-Hans"), ("nb", "no"),
                           ("ja-Hrkt", "ja-Jpan"), ("und", "en"),
                           ("en", "en")):
    assert _native.language_match_distance(desired, supported) == \
        language_match_distance(desired, supported), (desired, supported)
assert json.loads(_native.language_matching()) == language_matching()
for locale in ("de", "en", "ja", "ru", "pl", "he", "fil",
               "zh-Hant-TW", "de-AT", "nb-NO", "xx"):
    value = _native.grammatical_features(locale)
    assert (json.loads(value) if value is not None else None) == \
        grammatical_features(locale), locale
    assert json.loads(_native.grammatical_derivations(locale)) == \
        grammatical_derivations(locale), locale
    assert _native.person_list_gender(locale) == \
        person_list_gender(locale), locale
assert json.loads(_native.grammatical_data()) == grammatical_data()
for emoji, locale in (("😀", "en"), ("😀", "en-AU"), ("😃", "en-AU"),
                      ("👍", "en-US"), ("😀", "de-AT"), ("😀", "xx"),
                      ("😀", "nb-NO"), ("x", "en")):
    value = _native.emoji_annotation(emoji, locale)
    assert (json.loads(value) if value is not None else None) == \
        emoji_annotation(emoji, locale), (emoji, locale)
for locale in ("en", "en-AU", "en-US", "de", "ja", "xx", "bo", "nb-NO"):
    value = _native.emoji_annotations(locale)
    assert (json.loads(value) if value is not None else None) == \
        emoji_annotations(locale), locale
for key in ("ca", "co", "nu", "tz", "m0", "t0", "zz", "xx"):
    value = _native.bcp47_keyword(key)
    assert (json.loads(value) if value is not None else None) == \
        bcp47_keyword(key), key
assert json.loads(_native.bcp47_keywords()) == bcp47_keywords()
for code in ("cn11", "lud", "cnbj", "zz"):
    value = _native.subdivision_alias(code)
    assert (json.loads(value) if value is not None else None) == \
        subdivision_alias(code), code
for zone in ("Africa/Timbuktu", "America/Montreal", "CST6CDT", "SystemV/PST8", "America/Nope"):
    value = _native.zone_alias(zone)
    assert (json.loads(value) if value is not None else None) == \
        zone_alias(zone), zone
for locale in ("en", "en-US", "ja", "de-AT", "zh", "xx"):
    value = _native.person_names(locale)
    assert (json.loads(value) if value is not None else None) == \
        person_names(locale), locale
    assert _native.person_name_order(locale) == person_name_order(locale), locale
    assert _native.person_name_pattern(locale) == person_name_pattern(locale), locale
assert _native.person_name_pattern("en", order="givenFirst", length="short",
                                   usage="addressing", formality="formal") == \
    person_name_pattern("en", order="givenFirst", length="short",
                        usage="addressing", formality="formal")
assert _native.person_name_pattern("en", usage="nope") is None
for locale in ("de-u-co-phonebk", "en-US-u-ca-gregory-nu-latn", "en", "en-x-u-foo"):
    value = _native.locale_keywords(locale)
    assert (json.loads(value) if value is not None else None) == \
        locale_keywords(locale), locale
for locale in ("en", "de-AT", "ja", "xx"):
    value = _native.segmentations(locale)
    assert (json.loads(value) if value is not None else None) == \
        segmentations(locale), locale
    value = _native.sentence_suppressions(locale)
    assert (json.loads(value) if value is not None else None) == \
        sentence_suppressions(locale), locale
for unit, locale, form in (("length-kilometer", "de", "long"),
                           ("duration-hour", "de", "long"),
                           ("length-kilometer", "en", "long")):
    assert _native.unit_gender(unit, locale, form) == \
        unit_gender(unit, locale, form), (unit, locale)
for unit, count, locale, form, grammatical_case in (
        ("length-kilometer", "other", "de", "long", "dative"),
        ("length-kilometer", "one", "de", "long", "genitive"),
        ("length-kilometer", "other", "de", "long", "nope")):
    assert _native.unit_grammatical_pattern(unit, count, locale, form, grammatical_case) == \
        unit_grammatical_pattern(unit, count, locale, form, grammatical_case), (unit, locale)
for emoji, locale in (("👋🏻", "en"), ("👋🏻", "en-AU"), ("😀", "en")):
    value = _native.emoji_derived_annotation(emoji, locale)
    assert (json.loads(value) if value is not None else None) == \
        emoji_derived_annotation(emoji, locale), (emoji, locale)
for locale in ("en", "en-AU", "xx"):
    value = _native.emoji_derived_annotations(locale)
    assert (json.loads(value) if value is not None else None) == \
        emoji_derived_annotations(locale), locale
for code in ("JPY", "BHD", "CLF", "CAD", "DKK", "MRU", "HUF", "AMD", "USD", "ZZZ"):
    assert json.loads(_native.currency_fraction(code)) == currency_fraction(code), code
for locale in ("en", "en-GB", "ja", "th", "zh-Hant", "ar", "hi", "fr-CA",
               "es", "es-419", "en-001", "en-150", "xx"):
    value = _native.calendar_preference(locale)
    assert (json.loads(value) if value is not None else None) == \
        calendar_preference(locale), locale
    value = _native.time_data(locale)
    assert (json.loads(value) if value is not None else None) == \
        time_data(locale), locale
for locale in ("en", "en-GB", "ja", "de", "zh", "bg", "be", "hi-Latn", "xx"):
    value = _native.day_period_rules(locale)
    assert (json.loads(value) if value is not None else None) == \
        day_period_rules(locale), locale
for locale in ("en", "de", "ja", "bg", "es", "be", "xx"):
    for time in ("00:00", "03:59", "12:00", "12:01", "23:59"):
        assert _native.day_period(time, locale, "format") == \
            day_period(time, locale, "format"), (locale, time)
assert _native.day_period("12:00", "en", "selection") == \
    day_period("12:00", "en", "selection")
for locale in ("en", "en-GB", "fr-CA", "ja", "zh-Hant", "es-419", "en-001",
               "ar", "fr-FR", "en-GB-x", "xx"):
    value = _native.unit_preferences(locale)
    assert (json.loads(value) if value is not None else None) == \
        unit_preferences(locale), locale
for locale, category, usage in (
        ("en", "length", "default"),
        ("en", "length", "road"),
        ("en", "length", "person-height-imperial"),
        ("en", "area", "land-agriculture-grain"),
        ("ja", "temperature", "default"),
        ("xx", "length", "default")):
    value = _native.unit_preference(category, locale, usage)
    assert (json.loads(value) if value is not None else None) == \
        unit_preference(category, locale, usage), (locale, category, usage)
for locale in ("en", "en-GB", "en-001", "en-AU", "es-419", "es-AR", "pt-AO",
               "zh-Hant", "zh-Hant-TW", "zh-Hant-MO", "hi-Latn", "sr-Latn",
               "nb", "und", "xx", "ru-Latn", "en-Latn", "en-Latn-US", "en_US"):
    assert _native.parent_locale(locale) == parent_locale(locale), locale
for locale in ("yue", "yue-CN", "yue-Hans", "yue-Hant", "yue-Hant-CN", "zh", "en"):
    assert _native.collation_parent(locale) == collation_parent(locale), locale
for locale in ("en", "en-US", "zh", "zh-TW", "zh-Hant", "zh-Hant-TW", "sr-ME",
               "de-Latn-DE", "und", "und-TW", "und-Arab-AF", "en-ZZ",
               "en-Latn-ZZ", "EN-us", "en_US", "abq-TR", "xx", "xx-YY"):
    assert _native.maximize_locale(locale) == maximize_locale(locale), locale
for locale in ("zh-Hant", "zh-TW", "zh-Hant-TW", "sr-ME", "de-Latn-DE",
               "en-Latn-US", "und", "xx"):
    for favor in ("region", "script"):
        assert _native.minimize_locale(locale, favor) == \
            minimize_locale(locale, favor), (locale, favor)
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

# The composed-unit vocabulary (rhoella#168): binding vs host routing.
for locale in ("en", "fr", "de", "ja", "ru", "ar"):
    for form in ("long", "short", "narrow"):
        assert _native.unit_sequence(json.dumps(["1 h", "2 min", "3 s"]), locale, form) == \
            unit_sequence(["1 h", "2 min", "3 s"], locale, form=form), (locale, form)
        assert _native.coordinate_unit_name(locale, form) == \
            coordinate_unit_name(locale, form=form), (locale, form)
        for direction in ("east", "north", "south", "west"):
            assert _native.coordinate_unit_pattern(direction, locale, form) == \
                coordinate_unit_pattern(direction, locale, form=form), (locale, form, direction)
    for kind in ("hm", "hms", "ms"):
        assert _native.duration_pattern(kind, locale) == duration_pattern(kind, locale), (locale, kind)
assert _native.unit_sequence(json.dumps(["1 m", "30 cm"]), "xx", "long") == "1 m, 30 cm"
assert _native.duration_pattern("hm", "no") is None

# The relative-date vocabulary: binding vs host routing — the loud
# contract and the lookup-miss law included.
for locale in ("en", "fr", "de", "ja", "ru", "ar"):
    for field in ("year", "month", "week", "day", "hour"):
        assert _native.date_field_name(field, locale) == date_field_name(field, locale), (field, locale)
        for offset in (-2, -1, 0, 1, 2):
            assert _native.relative_date(field, offset, locale) == \
                relative_date(field, offset, locale), (field, offset, locale)
        for direction in ("future", "past"):
            for count in ("1", "2", "5", "21"):
                assert _native.relative_time_pattern(field, count, locale, direction) == \
                    relative_time_pattern(field, count, locale, direction), (field, count, direction, locale)
assert relative_date("day", -2, "en") is None, "lookup miss"
assert date_field_name("day", "no") is None, "no ladder"

# The RBNF discovery surface and the delimiters family: binding vs host
# routing (which dispatches to the binding), the loud contract included.
for locale in ("en", "de", "ru", "ja", "da"):
    assert json.loads(_native.rbnf_rulesets(locale)) == rbnf_rulesets(locale), locale
assert "spellout-cardinal-feminine" in rbnf_rulesets("de")["rulesets"], "de feminine"
assert _native.spellout(42, "de", "spellout-cardinal-feminine") == \
    spellout(42, locale="de", ruleset="spellout-cardinal-feminine"), "render de feminine"
try:
    rbnf_rulesets("xx")
    raise AssertionError("the loud contract did not raise")
except CldrError as e:
    assert 'no baked rbnf data for locale "xx"' in str(e), e
assert spellout(1.5) == "one point five"
assert ordinal(1.5) == "1.5"
assert _native.spellout_decimal("1.5", "en-US", "spellout-cardinal") == spellout(1.5)
assert _native.ordinal_decimal("1.5", "en-US", "spellout-ordinal") == ordinal(1.5)

# The date/time format patterns: binding vs host routing — the loud
# contract and the lookup-miss law included.
for locale in ("en", "fr", "de", "ja", "ru", "ar"):
    for kind in ("date", "time", "datetime"):
        for width in ("full", "long", "medium", "short"):
            assert _native.date_pattern(locale, kind, width) == \
                date_pattern(locale, kind, width), (locale, kind, width)
    for skeleton in ("yMd", "yMMMd", "yMMMMd", "E"):
        assert _native.date_skeleton(locale, skeleton) == \
            date_skeleton(locale, skeleton), (locale, skeleton)
assert date_pattern("no") is None, "date no ladder"
assert date_skeleton("en", "no-such") is None, "skeleton lookup miss"

# The currency vocabulary: binding vs host routing — the CLDR symbol
# fallback laws and the loud contract included.
for locale in ("en", "fr", "de", "ja", "ru", "ar"):
    for code in ("USD", "EUR", "JPY", "TRY", "RUB", "XXX"):
        assert _native.currency_name(code, locale) == currency_name(code, locale), (code, locale)
        for form in ("standard", "narrow"):
            assert _native.currency_symbol(code, locale, form) == \
                currency_symbol(code, locale, form= form), (code, locale, form)
        for count in ("0", "1", "2", "5", "21", "1.5"):
            assert _native.currency_pattern(code, count, locale) == \
                currency_pattern(code, count, locale), (code, count, locale)
assert currency_symbol("TRY", "fr") == "TRY", "the ISO-code symbol fallback"
assert currency_name("USD", "no") is None, "currency no ladder"

for locale in ("en", "de", "fr", "ja"):
    assert json.loads(_native.delimiters(locale)) == delimiters(locale), locale
assert _native.delimiters("xx") is None, "delimiters no ladder"

# The CLDR 49.1.0 surfaces: subdivision display names, number patterns and
# the locale display pattern — binding vs host routing.
for locale in ("en", "fr", "de", "ja", "ru", "ar", "zh", "en-GB", "xx", "bo"):
    value = _native.subdivision_names(locale)
    assert (json.loads(value) if value is not None else None) == \
        subdivision_names(locale), locale
    for code in ("ad02", "gbeng", "usca", "nope", "gb"):
        assert _native.subdivision_name(code, locale) == \
            subdivision_name(code, locale), (code, locale)
for locale in ("en", "fr", "de", "ja", "ru", "ar", "hi", "en-GB", "xx"):
    value = _native.number_patterns(locale)
    assert (json.loads(value) if value is not None else None) == \
        number_patterns(locale), locale
    value = _native.locale_display_pattern(locale)
    assert (json.loads(value) if value is not None else None) == \
        locale_display_pattern(locale), locale
print("native CLDR parity OK")

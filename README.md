# rhoella-py

[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/rhoella/rhoella-py/badge)](https://securityscorecards.dev/viewer/?uri=github.com/rhoella/rhoella-py)

The Python port of [rhoella](https://github.com/rhoella/rhoella) — a
minimal Fluent (FTL) engine for Metanorma (from the Greek ῥοία: the
flow). Conformance contract: the vendored `testsuite/` snapshots
rhoella/rhoella-testsuite at a pinned tag; CI re-verifies the
snapshot against the testsuite repo and runs the parity, conformance
and API-accessor suites (upstream classification + resolution vectors
+ the reference-pinned introspection surface).

    python3 test_parity.py
    python3 test_behavior.py
    python3 test_api.py

## The CLDR surface (optional data package)

rhoella carries the CLDR code — the sealed-package loader (lazy,
checksum-verified against the manifest sha256 seals), the RBNF
evaluator, the package-fed plural rules, the NUMBER/DATETIME/SPELLOUT/
ORDINAL/LIST default registry and the engine API:

    from rhoella import spellout, ordinal, list, plural_category, plural_range, week_data, measurement_data, currency_fraction, calendar_preference, time_data, day_period, unit_preference, parent_locale, collation_parent, maximize_locale, minimize_locale, canonical_locale, numbering_system, numbering_systems, default_numbering_system, other_numbering_systems, territory_containment, territory_contains, territory_containers, windows_zone, windows_zones, windows_zone_name, subdivision_contains, subdivision_container, subdivision_containment, character_fallback, character_fallbacks, language_matching, language_match_distance, grammatical_data, grammatical_features, grammatical_derivations, person_list_gender, emoji_annotation, emoji_annotations, bcp47_keywords, bcp47_keyword, subdivision_alias, zone_alias, person_names, person_name_order, person_name_pattern, locale_keywords, segmentations, sentence_suppressions, grapheme_boundaries, word_boundaries, sentence_boundaries, line_break_opportunities, segment, transforms, transform_lookup, transliterate, convert_unit, convert_unit_to_parts, convert_unit_to_preferred, unit_quantity, unit_gender, unit_grammatical_pattern, emoji_derived_annotation, emoji_derived_annotations, calendar_symbols, unit_name, rbnf_rulesets, currency_name, date_pattern, relative_date, case_map, qa_catalog, diff_catalog, pseudo_localize, script_metadata, territory_info, primary_zone, calendar_data, code_mappings, language_group, language_groups

    spellout(42, "ja")                  # 四十二
    ordinal(1)                          # first
    list(["ISO", "IEC", "ITU"])         # ISO, IEC, and ITU
    plural_category("1", "en-US")       # one
    plural_range(1, 2, "ru")            # few — 1–2 дня (plural ranges)
    week_data("en-GB")["first_day"]     # mon — the week starts Monday (week data)
    currency_fraction("JPY")["digits"]  # 0 — zero fraction digits (currency fractions)
    calendar_preference("ja")           # ["gregorian", "japanese"] (calendar preference)
    time_data("en")["preferred"]        # "h" — the 12-hour cycle (time data)
    day_period("15:00", "en")           # "afternoon1" (day-period rules)
    unit_preference("length", "en")     # [{"unit": "mile"}, {"unit": "foot"}, {"unit": "inch"}]
    unit_preference("length", "en", "road")  # mile >= 0.5, foot >= 100, ...
    parent_locale("en-AU")              # "en-001" (the CLDR parent override)
    collation_parent("yue")             # "zh-Hant" (collation component)
    maximize_locale("zh-TW")            # "zh-Hant-TW" (likely subtags)
    minimize_locale("zh-Hant-TW")       # "zh-TW"
    measurement_data("en-GB")["measurement_system"]  # "UK"
    measurement_data("en-CA")["paper_size"]          # "US-Letter"
    canonical_locale("iw")              # "he" (locale aliases)
    numbering_system("arab")["digits"]  # "٠١٢٣٤٥٦٧٨٩" (numbering systems)
    default_numbering_system("bn")      # "beng"
    other_numbering_systems("zh")["finance"]  # "hansfin"
    territory_containment("001")["contains"]  # ["019", "002", ...] (territory containment)
    territory_contains("021")           # ["BM", "CA", "GL", "PM", "US"]
    territory_containers("US")          # ["021", "UN"]
    windows_zone("Eastern Standard Time", "CA")  # ["America/Toronto", "America/Iqaluit"]
    windows_zone_name("America/New_York")  # "Eastern Standard Time"
    subdivision_contains("GB")          # ["gbeng", "gbnir", "gbsct", "gbwls"]
    subdivision_container("usak")       # "US"
    character_fallback("U+2015")        # ["—", "-"]
    character_fallbacks()["U+00AD"]     # ["-"]
    language_match_distance("en-AU", "en-GB")  # 3 (language matching)
    language_match_distance("en-US", "en-GB")  # 5
    len(language_matching()["language_match"]) # 381
    grammatical_features("de")["grammatical_case"]  # ["nominative", "genitive", "dative", "accusative"]
    grammatical_features("ru")["units"]["grammatical_case"]  # 6 units-scope cases
    grammatical_derivations("de")["derive_compound"]["gender"]["times"]  # "1"
    person_list_gender("es")            # "maleTaints"
    grammatical_data()["locales"]["en"] # {}
    emoji_annotation("😀")["tts"]       # ["grinning face"] (emoji annotations)
    emoji_annotation("😀", "en-AU")    # the en fallback
    len(emoji_annotations("en"))        # 1975
    len(emoji_annotations("en-AU"))     # 310 (the partial override map)
    bcp47_keyword("ca")["values"]["gregory"]["alias"]  # "gregorian" (BCP 47 keywords)
    subdivision_alias("cn11")           # {"replacement": "cnbj", "reason": "deprecated"}
    zone_alias("Africa/Timbuktu")       # {"replacement": "Africa/Bamako", ...}
    locale_keywords("de-u-co-phonebk")  # {"co": "phonebk"} (BCP 47 -u- keywords)
    len(sentence_suppressions("en"))    # 151
    grapheme_boundaries("👨‍👩‍👧‍👦a")      # [0, 7, 8] — UAX #29 code point offsets
    word_boundaries("Hello, world!")    # [0, 5, 6, 7, 12, 13]
    sentence_boundaries("Hi. Bye!")     # [0, 4, 8]
    sentence_boundaries("Το κείμενο; Ναί.", locale="el")  # [0, 12, 16] (locale rules)
    line_break_opportunities("ab cd")   # [3, 5] — UAX #14, no 0, ends at len
    segment("héllo", "grapheme")        # ["h", "é", "l", "l", "o"]
    unit_gender("length-kilometer", "de")        # "masculine"
    unit_grammatical_pattern("length-kilometer", "other", "de", grammatical_case="dative")
                                            # "{0} Kilometern"
    emoji_derived_annotation("👋🏻")["tts"]  # ["waving hand: light skin tone"]
    person_name_order("ja")              # "surnameFirst" (person names)
    person_name_pattern("en")            # "{given-informal} {surname}"
    calendar_symbols("en")              # months / days / dayPeriods
    calendar_symbols("en", "hebrew")    # non-gregorian calendar tables
    time_zone_name("America/New_York")  # Eastern Time (time zone names)
    unit_name("length-kilometer", "de")     # Kilometer
    unit_pattern("length-kilometer", count=3)   # {0} Kilometer
    unit_compound_pattern("per", locale="de")   # {0} pro {1}
    len(rbnf_rulesets("de")["rulesets"])    # 50 — the discovery surface
    spellout(42, "de", ruleset="spellout-cardinal-feminine")  # zwei­und­vierzig
    currency_name("USD", "fr")               # dollar des États-Unis
    currency_symbol("USD", "fr")             # $US
    currency_pattern("USD", 1, "fr")         # {0} dollar des États-Unis
    date_pattern("fr", "date", "long")       # d MMMM y
    date_skeleton("en", "yMd")               # M/d/y
    date_field_name("day", "fr")             # jour
    relative_date("day", -1, "fr")           # hier
    relative_time_pattern("day", 2, "fr", "past")  # il y a {0} jours

The same five functions are registered in every Bundle's default
registry, so `{ SPELLOUT($n) }` renders inside messages directly; a
Bundle's registry is the only source of function behavior. NUMBER
carries the Intl.NumberFormat option subset Fluent specifies
(`signDisplay`, `style` percent/currency/unit, `notation` scientific/
engineering/compact, significant digits, `numberingSystem`), and
DATETIME renders ISO-8601 input through the sealed date patterns and
skeletons (`dateStyle`/`timeStyle`, component options, hour cycles,
`timeZoneName`) — the oracle is
`testsuite/semantics/expected/fluent-functions.json`.

Text segmentation evaluates the sealed CLDR 49.1 rule chains
(`segmentation-rules.json`) over the UCD 18.0.0 property tables
(`unicode-properties.json`) — no ICU: UAX #29 extended grapheme
clusters, word and sentence boundaries and UAX #14 line-break
opportunities (`grapheme_boundaries`, `word_boundaries`,
`sentence_boundaries`, `line_break_opportunities`, and `segment(text,
kind)` returning the substrings). Boundaries are Unicode code point
offsets; the locale overrides (`el`, `en-US-POSIX`, `ja`, `zh`,
`zh-Hant`) resolve through the subtag ladder and any other locale uses
the root rules; an unknown `segment` kind raises `ValueError`. The
grapheme chain carries the Unicode 18.0.0 final GB9c rule as a baked
override (rhoella-cldr 0.2.54 replaces CLDR 49.1's pre-revision rule
9.3 with `InCB=Linker InCB=Extend* × InCB=Consonant`; UCD 18.0.0
grapheme break tests pass 853/853). The oracle is
`fixtures/segmentation-oracle.json` (281 cases, replayed by
`test_segmentation.py`).

CLDR transforms evaluate the sealed 49 transform rules
(`transforms.json` — 380 transforms, **285 supported**: UnicodeSet
string elements like `{abc}`, `Any-Title`/`Title`, `\xHH` escapes,
quoted backslashes and the width special-inverse pair; the 95
unsupported ones chain to transforms the package does not carry) over
the UCD 18.0.0 properties: `transforms()` lists the catalogue with its
`supported` flags, `transform_lookup(id)` resolves an id, alias,
backward alias or script short name (`Hira-Latin`, `Latin-Cyrillic`,
`Any-Lower`, `Any-Title`) to `{"transform", "direction", "supported"}`,
and `transliterate(text, id)` applies a transform or a predefined
operation (`NFC`, `NFD`, `Lower`, `Upper`, `Title`,
`Halfwidth-Fullwidth`, ...):

    transliterate("Привет мир", "Cyrillic-Latin")   # Privet mir
    transliterate("こんにちは", "Hiragana-Latin")     # kon'nichiha
    transliterate("Privet mir", "Latin-Cyrillic")   # Привет мир
    transliterate("hello world", "Any-Title")       # Hello World
    transliterate("ԵՎ", "Armenian-Latin/BGN")       # YEV

Unit conversion evaluates the sealed conversion tables
(`unit-conversion.json`: prefixes, constants, quantities, 157
convertUnits with factors and offsets) with exact rational arithmetic
and a plain decimal result: `convert_unit(value, from_unit, to)` (the
reference's `from:` is a Python keyword), `convert_unit_to_parts(value,
from_unit, to)` for mixed chains (`"foot-and-inch"` or a unit list),
`convert_unit_to_preferred(value, from_unit, locale="en-US",
usage="default")` applying the locale's ranked unit preferences, and
`unit_quantity(unit)` for a unit's CLDR quantity:

    convert_unit(3.5, "kilometer", "meter")                    # 3500
    convert_unit(0, "celsius", "fahrenheit")                   # 32
    convert_unit_to_parts("1.88", "meter", "foot-and-inch")    # foot 6, inch 2.01574803149606
    convert_unit_to_preferred("5", "kilometer", locale="en-US") # mile 3.10685596118667
    unit_quantity("mile-per-hour")                             # speed

The oracles are `fixtures/transforms-oracle.json` (137 cases, 20
lookups, the 285-id supported list, 4 errors — `test_transforms.py`)
and `fixtures/unit-conversion-oracle.json` (600 cases, 11 errors —
`test_unit_conversion.py`). Errors live in `rhoella.transforms`
(`UnknownTransformError`, `UnsupportedTransformError`) and
`rhoella.unit_conversion` (`UnknownUnitError`, `IncompatibleUnitsError`,
base `Error`); a mixed source/target or a malformed value raises
`ValueError`.

The four Unicode normalization operations (`NFC`, `NFD`, `NFKC`,
`NFKD` — through `transliterate(text, "NFKC")` and the rule filters
`::NFC;` etc.) evaluate the baked **UCD 18.0.0** tables on every path,
never the host `unicodedata` (whose Unicode version follows the Python
interpreter — 3.10 is Unicode 13.0): the canonical decomposition and
combining-class tables are the generated `rhoella/normalization_data.py`
(2,081 decompositions, 1,002 nonzero classes; from the reference's
`collation_nfd.rb` by `tools/gen_normalization_data.rb`) and the
compatibility decompositions (3,901) and `Full_Composition_Exclusion`
set (1,120) come from the sealed `normalization.json` artifact. `NFD`
needs only the baked code constants; `NFC`, `NFKC` and `NFKD` read
`normalization.json` and raise the loud `CldrError` without the
package. The oracle is `fixtures/normalization-oracle.json` (1,259
cases × 4 forms, sha256 `28d98401…` — `test_normalization.py`); the
parsed tables are memoized in `Context.normalization` and cleared with
the data source.

Locale-aware case mapping (`case_map(text, locale, kind)` —
`upper`, `lower`, `title` or `fold`; an unknown kind raises
`ValueError`) evaluates the baked **Unicode 18.0.0** tables on every
path, never the host `str.upper()`/`str.lower()`: the sealed
`casing.json` artifact (simple mappings 1,525/1,508/1,529, the 120
SpecialCasing entries including the conditional rules — Final_Sigma,
After_Soft_Dotted, More_Above, Before_Dot, After_I, Not_Before_Dot —
and the full 1,606-entry case folding plus the 2 Turkic entries) and the
sealed `unicode-properties.json` properties (Cased, Case_Ignorable,
Soft_Dotted, combining classes). The locale's language subtag selects
the `tr`/`az`/`lt` SpecialCasing entries; titlecasing runs word by word
over the engine's UAX #29 word boundaries. The oracle is
`fixtures/case-oracle.json` (8,737 cases, sha256 `d70f7c33…` —
`test_case_map.py`); the parsed tables are memoized in
`Context.case_map` and cleared with the data source (`Cldr.casing()`
exposes the raw artifact).

The localization workflow toolkit (`qa_catalog`, `diff_catalog`,
`pseudo_localize`): `qa_catalog(source, target, source_locale,
target_locale)` compares an FTL translation catalog with its source
and returns the deterministic findings — `parse-error`,
`missing-message`, `extra-message`, `missing-attribute`,
`extra-attribute`, `missing-variable`, `extra-variable`,
`missing-term`, `extra-term`, `missing-plural-arm` (against the target
locale's CLDR plural categories) and `identical-to-source`;
`diff_catalog(old, new)` returns `added`, `removed`, `changed-value`,
`changed-attribute`, `added-attribute`, `removed-attribute`,
`variable-added`/`removed`, `term-added`/`removed`,
`arm-added`/`removed`; `pseudo_localize(text)` maps the 52 ASCII
letters to accented counterparts. The oracle is
`fixtures/catalog-workflow-oracle.json` (14 qa + 6 diff + 5 pseudo —
`test_catalog_workflow.py`).

The CLDR supplementary register (rhoella-cldr 0.2.58): plain
case-sensitive code lookups — no ladder, no fallback, `None` for an
unknown code — over the six sealed CLDR 49.1 supplement artifacts:
`script_metadata(script)` (184 scripts: rank, age, sample_char,
id_usage, rtl, has_case, shaping_req, …), `territory_info(territory)`
(258 territories: population, gdp, literacy_percent, per-language
records), `primary_zone(territory)` (11 territories → primary IANA
zone), `calendar_data(calendar)` (18 calendars: calendar_system,
inherit_eras, eras), `code_mappings(code)` (492 territory and currency
codes: alpha3, numeric, fips10), and `language_group(group)` /
`language_groups(language)` (116 groups and the reverse index). The
oracle is `fixtures/supplementary-register-oracle.json` (1,496 cases —
`test_supplementary_register.py`); the same lookups are on
`rhoella.cldr` (`Cldr.script_metadata`, `Cldr.territory_info`, …).

The DATA is not bundled: it lives in the optional
[rhoella-cldr](https://github.com/rhoella/rhoella-cldr) package. Attach
it in one of three ways (checked in this order):

1. an explicit directory — `load_cldr_data("<dir>")` (the rhoella-cldr
   layout: manifest.json + artifacts);
2. the `RHOELLA_CLDR_DATA` environment variable pointing at such a
   directory;
3. the installed `rhoella-cldr` package (discovered through
   importlib.resources).

Without data the locale functions raise the named `CldrError` — loud,
never silently wrong; the core Fluent functions are unaffected. Every
load verifies the artifact seals; a corrupted copy fails loudly with a
checksum mismatch instead of serving wrong locale data. The test
fixtures are pinned to rhoella-cldr 0.2.58 (1,332 artifacts; the 0.2.58
delta adds `casing.json` and the six supplementary-register artifacts
`script-metadata.json`, `territory-info.json`, `primary-zones.json`,
`calendar-data.json`, `code-mappings.json`, `language-groups.json`). Rule syntax
beyond the RBNF evaluator's documented spellout subset raises
`UnsupportedRuleError` rather than approximated output.

## Context architecture

Module state lives in exactly two layers (owner ruling 2026-12-23):
**Data** (`rhoella/data.py`) is global read-only content — the attached
reader, the seals, the parsed artifacts, the verified punctuation
profiles and the derived locale indexes, shared by identity across
calls; **Context** (`rhoella/context.py`) is the state compiled FROM the
data — the RBNF rule-group cache. A source change (`set_cldr_data` /
`load_cldr_data` / `clear_cldr_data`) resets both layers together. The
native extension is a separate engine handle, not one of the layers.

## Free-threaded Python

The PyO3 extension declares `Py_MOD_GIL_NOT_USED`
(`#[pymodule(gil_used = false)]`) and runs every pure-Rust call under
`py.detach`, so on a free-threaded interpreter (3.14t+, PyO3 0.30's
free-threaded floor) importing `rhoella._native` keeps the GIL disabled
and concurrent native calls run in parallel. Free-threaded wheels ship
beside the `cp310-abi3` set (3.10–3.14 GIL builds): version-specific
`cp314t` wheels (3.14t has no free-threaded stable ABI) and the PEP 803
`abi3t` stable-ABI wheel for 3.15t+ (`abi3t-py315` crate feature). On a
standard GIL build nothing changes — the binding still releases the
GIL around each call (`test_gil.py`).

`test_freethreaded.py` checks the contract on a free-threaded build
(it skips on a standard GIL build): the GIL stays disabled after
`import rhoella`, and two concurrent heavy native calls finish in
parallel (the parallel-overlap check is skipped on a runner that cannot
run two CPU-bound Python threads in parallel either). `NativeBundle`
stays thread-confined (`#[pyclass(unsendable)]` — PyO3 enforces its
owning thread at runtime); the CLDR state is behind a mutex, so
concurrent lookups are safe and the heavy comparators run lock-free
once compiled.

## Trust signals

- **Build provenance (SLSA)**: the release workflow attests every
  distribution it uploads (the wheels and the sdist) with
  `actions/attest-build-provenance`; verify a downloaded file with
  `gh attestation verify rhoella-<version>-<tag>.whl --repo rhoella/rhoella-py`.
- **Trusted Publishing**: PyPI uploads use OIDC — no long-lived registry
  tokens exist in this repository.
- **OpenSSF Scorecard**: the weekly `scorecard.yml` workflow scores the
  repository and publishes the result (badge above).
- **Security policy**: see [SECURITY.md](SECURITY.md) — report privately
  through GitHub's vulnerability reporting.
- The CLDR data package (`rhoella-cldr`) is checksum-sealed: every
  artifact is SHA-256 verified against `manifest.json` before use, and a
  tampered or missing artifact fails loudly (`CldrError`).

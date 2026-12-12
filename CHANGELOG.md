# Changelog

Every notable change is documented here, newest first. The GitHub
Release objects are the canonical record — this file mirrors them
(rhoella/rhoella-py).

## [v0.3.13](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.13) — 2026-12-12

The error messages render the reference's `inspect` forms: every message that embeds a value used Python's `repr`, printing `'single-quoted'` ids where the reference prints `"double"` — `unknown message 'missing'` against `unknown message "missing"` — across the resolution, function, rule, CLDR and punctuation errors (48 sites). One shared helper (`rhoella/_inspect.py`: nil/true/false, JSON-style double-quoted strings) carries the reference's rendering.

The gate: the error vectors (rhoella-testsuite **v0.1.14**) now pin `error_message` beside the class, with three reachable cases — an unknown attribute, a missing attribute reference and the budget bomb — and this leg's parity harness compares the text and passes the attribute. The native lane is covered too: the **PyO3 binding no longer doubles the error prefix** ("Kind: Kind: message" — its `format!` fed `Display`, which already carries the kind), and the host classifies the native error text by kind and carries the bare message, byte-identical with the pure path. CI pins the snapshot at v0.1.14.

## [v0.3.12](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.12) — 2026-12-12

The surrogate-straddle vectors join the parity suite (rhoella-testsuite **v0.1.13**): pairs of UTF-16 surrogate halves split across two adjacent placeables render the astral emoji — the pure core has always paired them, and the PyO3 crate moves from rhoella 0.3.13 to **0.3.14** so the native lane does too (the core flushed its run per placeable; rhoella-rs#38). CI pins the snapshot at v0.1.13.

## [v0.3.11](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.11) — 2026-12-12

The parse errors carry the reference's wording and window: every positional message says `at` where this leg said `near`, the expected-character message carries the inspect form (`expected "}"`), and the context is the reference's window — ten characters back from the position, twenty forward, double-quoted — where this leg printed a forward-only twelve-character single-quoted slice. Day-one port drift the class-only error vectors could not see (rhoella-rs#35 found it through the Ruby gem's native lane). The PyO3 crate moves from rhoella 0.3.9 to **0.3.13**, so the native lane carries the same fix (and the core's single-pass parse).

The gate: `test_parse_errors.py` consumes the new `parse-errors.json` vectors (rhoella-testsuite **v0.1.12**) — 40 raw-pattern cases with the reference's exact error text and the argument-grammar value cases; CI runs it.

## [v0.3.10](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.10) — 2026-12-11

The audit corrections wave: the bundled `punctuation_profiles/` carries the 2026-12-11 source audit's four profile corrections — the deu separator's fabricated DIN section number removed, the deu number-grouping note recording DIN's spaces-for-quantities / points-for-money practice beside the CLDR point, the est profile dropping the false engine-overlay baseline (no i18n-et exists; prescribed from ÕS/EKI), and the rus quote note carrying the Rules § 193 handwritten-vs-printed nuance. Vendors the testsuite snapshot v0.1.11; no API change.

## [v0.3.9](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.9) — 2026-12-11

The eleven-profile punctuation wave: `deu-Latn` and the ITU official languages (`ara-Arab`, `fra-Latn`, `rus-Cyrl`, `spa-Latn`) and `est-Latn` join the bundled family — the full 20-construct inventory with per-construct authorities, and the lookup vectors at 47 lanes verified against the vendored snapshot v0.1.10.

## [v0.3.8](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.8) — 2026-12-11

The Python leg of the context wave (#27): `Bundle.has_message`, the Overriding ruling (a duplicate id or registration records an error and the first definition wins), Parser error records with attribute-level recovery, and the `use_isolating` option — the reference's U+2068/U+2069 isolation semantics ported into the pure core, with the native lane standing down for isolated bundles. The argument grammar gains nested function calls and member references; the public `format()` gains the options bag the reference contract carries.

The behavior runner is a full mirror of the reference runner — no more wholesale suite skips: **172 asserts passing, 7 skipped**, exactly the reference. The PyO3 crate moves from rhoella 0.3.2 to 0.3.9 (lock included) so the native lane carries the same semantics; vendors the testsuite snapshot v0.1.9.

## [v0.3.7](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.7) — 2026-12-10

The exact-tag `_aliases` helper in the punctuation loader had no caller — resolution goes through the seal's legacy map and `_structured_match`, whose `_language_aliases` reads the verified profiles directly (#25). No behavior change: `test_punctuation.py` and the API checks stay green.

## [v0.3.6](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.6) — 2026-12-09

The per-locale **CLDR delimiters** surface joins the Python engine (rhoella-cldr 0.2.7, rhoella#93's follow-up): `rhoella.delimiters(locale)` / `Cldr.delimiters` — quotation_start/end and alternate_quotation_start/end, read through the seal; None for locales the package lacks (the fallback law).

The tests' cldr fixture gains the delimiters family (97 artifacts sealed into the fixture manifest alongside the 353) and the test asserts the CLDR 49 en bytes through the seal.

## [v0.3.5](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.5) — 2026-12-09

The punctuation profiles re-key to **written-language codes** (ISO 24229): `jpn-Jpan`, `zho-Hans`, `zho-Hant-TW`, `zho-Hant-HK`, `eng-Latn`. The loader resolves by **components** — the exact key → the seal's legacy map (whole conversion with a stderr warning; a Hant tag can never inherit the Simplified mapping) → the structured match (language, script EXACTLY, country refining first; the bare language/script and the ambiguous region are the named misses).

The document override tier joins: `rhoella.punctuation(locale, variant, overrides)` — a String selects a whole form from the construct's own forms map (`selected_form` records it), an object merges structurally, and anything else is the loud `PunctuationError`. The materialize step flattens each construct's default form at load; the profiles return as immutable mappings.

The vectors ride the new identity: 24 lookup lanes. **133 pass / 46 skipped**, matching the other runners (rhoella-testsuite v0.1.8).

## [v0.3.3](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.3) — 2026-12-08

The bundle-level **transform** option joins the Python engine (rhoella#93's conformance wave): `Bundle(transform=...)` — a callable applied to the pattern's TEXT elements at format time, never to string literals, number literals, variables, function results or variant keys. The merged text run carries its string-literal segments as spans (unit space, mapped through the surrogate-pair decode into decoded-char space; a pair straddling a text↔literal boundary belongs to the span it starts in).

Default: no transform, no behavior change — parity 62, conformance 39, api 20 green. The behavior suite's last skip class is closed: **133 pass / 46 skipped**, matching the Rust and TypeScript runners (rhoella-testsuite v0.1.7).

## [v0.3.2](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.2) — 2026-12-08

The construct-typed punctuation profiles join the Python engine (rhoella#93): `rhoella.punctuation(locale, variant=None)` plus `punctuation_locales/variants/profile/verify` and the canonical-JSON serializer/digest pair. The bundled family (`rhoella/punctuation_profiles/`, the suite snapshot's canonical JSON) is checksum-verified against its own seal on load; profiles return as immutable mappings, like the reference's deep-frozen hashes; a miss is the named `PunctuationError`, never a silent fallback.

The vectors reproduce byte-for-byte against the Ruby reference's digests (compact separators, keys sorted recursively — cross-checked across the Ruby, Rust and Python serializers). The bundled family equals the vendored suite snapshot (rhoella-testsuite v0.1.6): ja, zh-CN, zho-Hant-TW and zho-Hant-HK.

## [v0.3.1](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.1) — 2026-12-07

The shared core's CLDR surface is bound for Python through PyO3, and the public Python API now runs on that core whenever a data package is attached — the pure-Python readers stay as the fallback.

### Added

- The PyO3 CLDR surface: release, locales, verify, plural rules/category, calendar symbols, list patterns and list, number symbols and format, RBNF, display names, spellout, ordinal (rhoella/rhoella#31), with a parity gate against the pure readers in CI.
- The locale-aware raw format and its full options (locale + isolation), bound from the core.
- `NativeBundle` (`add_resource`, `format`, `set_locale`) over the core's default registry, and the public `Bundle` routed through it when a data package is attached.

### Changed

- With a package attached (`load_cldr_data("<dir>")`, `RHOELLA_CLDR_DATA`, or the installed `rhoella-cldr`), the CLDR functions and default `Bundle` instances call the native core; registered callables, non-default options and array/object variables stay on the pure readers. Native errors re-raise as `CldrError`; `RHOELLA_ENGINE=ruby` forces the pure engine.

### Compatibility

No API change for callers not attaching a package: the pure readers behave as in 0.3.0.

**Full Changelog**: https://github.com/rhoella/rhoella-py/compare/v0.3.0...v0.3.1

## [v0.3.0](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.0) — 2026-12-04

### Removed (rhoella/rhoella#36)

- The PyO3 `render_number` / `render_number_delta` / `set_profiles_data_dir` functions, `rhoella/number_profiles.py`, `test_profiles.py`, and `fixtures/profiles/**`.

Numbers render in plurimath; the package keeps the pure engine, the CLDR readers (plural categories, spellout/ordinal, list, calendar symbols, number config, display names), and the core collation binding.

## [v0.2.2](https://github.com/rhoella/rhoella-py/releases/tag/v0.2.2) — 2026-12-04

### Added

- **Collation tailorings** (rhoella/rhoella#38): `rhoella.collation_sort_key(input, locale=None)` / `collation_compare(a, b, locale=None)` through the PyO3 binding over the Rust core 0.2.3 — 58 keys across 13 locales byte-identical to the Ruby reference; the native module builds in CI.
- **Display names** (rhoella/rhoella#39): `rhoella.display_name(code, locale, kind)` in the pure-Python CLDR reader — 688 Ruby-reference oracle cases match.

Data package: `rhoella-cldr` 0.2.4 on PyPI.

## [v0.2.1](https://github.com/rhoella/rhoella-py/releases/tag/v0.2.1) — 2026-12-03

- `rhoella.number_format(locale)`: the CLDR number config with the grouping sizes read off the decimal pattern (`primary` / `secondary`) and `minimum_grouping_digits` as an int — equal JSON to the Ruby reference. `number_symbols` is unchanged. (#35)
- `rhoella.number_profiles.render_number` and `set_profiles_data_dir` raise a `DeprecationWarning`: number rendering lives in plurimath; removal follows in a later release. (#36)

Published to PyPI.

## [v0.2.0](https://github.com/rhoella/rhoella-py/releases/tag/v0.2.0) — 2026-12-02

The Python binding of the localization engine joins the collation surface (rhoella#27):

- `rhoella.collation_compare` / `collation_sort_key`: the UTS#10 comparator over the sealed root table, gate-verified against the normative UCA-16 CollationTest (206,311 pairs, all ordered) — byte-identical to the Ruby, Rust and JS engines.
- `set_cldr_data_dir` points the engine at the sealed rhoella-cldr package (0.2.2+ on PyPI).


# Changelog

Every notable change is documented here, newest first. The GitHub
Release objects are the canonical record — this file mirrors them
(rhoella/rhoella-py).

## [v0.3.79](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.79) — 2027-01-01

Core lock **0.3.82** — the primitive performance round (rhoella-rs#167, rhoella-rs#166). The PyO3 core lock (`rust/Cargo.lock`) moves from rhoella 0.3.81 to 0.3.82: the native route carries the second primitive performance wave — an optionless `NUMBER($n)` fast path for plain non-negative decimals in one pass (number format 177 → 35.7 ns, now 0.54× of ICU4X — faster than ICU4X on that row), a single-buffer list composer with cached patterns taken under the guard without an `Arc` clone (152.7 → 116 ns, 1.40× ICU4X), collation comparison on stack scratch buffers with an ASCII direct weight table and bitmap (832 → 298 ns, 1.30× ICU4X), a single-pass integer-magnitude parse, and `Formatter` borrowing the bundle transform instead of cloning it. The eight-engine primitive gate bars were tightened (number 2×, list 3×, collation 2.5×, plural 13×) and `docs/benchmarks.md` records the methodology; the repository also gains the GitHub Action (`action.yml`) and the `ghcr.io/rhoella/rhoella` container image workflow. No Python source change, no fixture change (rhoella-cldr 0.2.57), testsuite stays at v0.1.31.

## [v0.3.78](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.78) — 2027-01-01

The Python leg's normalization is pinned to **UCD 18.0.0** (rhoella/rhoella#125, the deferred half of #470): the four predefined transforms `NFC`, `NFD`, `NFKC` and `NFKD` now evaluate the baked tables on every interpreter instead of the platform's bundled Unicode version (`unicodedata` on Python 3.10 is Unicode 13 — the 68 UCD-18-new compatibility entries and the 34 new combining classes differed). `rhoella/normalization_data.py` is generated from the reference's UCD 18.0.0 `collation_nfd.rb` by `tools/gen_normalization_data.rb` (2,081 canonical NFD decompositions, 1,002 nonzero combining classes, deterministic); `rhoella/normalization.py` ports the reference's `worker_nfd` / `worker_nfc` / `worker_nfkd` / `worker_nfkc` exactly (recursive canonical and compatibility decomposition with the Hangul algorithm, stable combining-class ordering, canonical composition skipping `Full_Composition_Exclusion` composites); the compatibility decompositions (3,901) and composition exclusions (1,120) come from the sealed rhoella-cldr 0.2.57 `normalization.json` through the new `Cldr.normalization()` accessor and are memoized in `Context.normalization` (cleared with the data source). The no-data law mirrors the reference: `NFD` works from the constants alone, `NFC`/`NFKC`/`NFKD` raise the loud `CldrError` without the package. `test_normalization.py` replays the shared 1,259-case oracle `fixtures/normalization-oracle.json` (`28d98401…`) — 5,036 checks (1,259 × 4 forms) byte-for-byte — plus contract pins (UCD-18-new compatibility points U+0558/U+209D, exclusions U+0958, the U+212B/U+00C5 shadow, Hangul, the new combining classes) and the no-data behavior; the testsuite moves to v0.1.31 (the Unicode normalization section of `RUNTIME-CONTRACT.md`). The PyO3 core lock (`rust/Cargo.lock`) moves from rhoella 0.3.80 to 0.3.81 — the cold-start performance wave (flat span arena per resource, plain-span cold format path, lazy parser-error rendering, SWAR line scan, i128 plural fast path: cold start 1.33 → ~0.85–1.17 µs, allocations 28 → 9 cold); no fixture change (rhoella-cldr 0.2.57).

## [v0.3.77](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.77) — 2027-01-01

Core lock **0.3.80** and the CLDR 0.2.57 fixture. The PyO3 core lock (`rust/Cargo.lock`) moves from rhoella 0.3.79 to 0.3.80 — the native route carries the UCD 18.0.0 normalization tables (canonical + compatibility decompositions and the composition exclusions, NormalizationTest 20,171/20,171), the `migrate icu-mf1` converter, the ClusterFuzzLite / cargo-vet / reproducible-build gates and the committed `Cargo.lock`, with the plural laws, transforms and the cycle guard unchanged. The fixture is **rhoella-cldr 0.2.57** (1,325 artifacts): the delta is `normalization.json` — the UCD 18.0.0 normalization compatibility data (3,901 compatibility decompositions and 1,120 `Full_Composition_Exclusion` code points) sealed beside the existing UCD 18.0.0 property tables; the testsuite stays at v0.1.30 (`surfaces.json` 182, `core.json` 119 vectors) and the oracles are unchanged.

## [v0.3.76](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.76) — 2027-01-01

The 2027 wave: the PluralRules fixes, the Unicode 18 rules, trust signals, the wider transforms engine, and the cycle-guard fix. **PluralRules laws** (rhoella/rhoella#462): `operands_for` discards the sign (`n = |x|`), `a..b` ranges match integer-valued operands only, and `category` resolves the full locale through the CLDR plural_rules subtag ladder (pt-PT wins over pt) with the RULES override under full locale then language; `fixtures/cldr/plural-ranges-oracle.json` regenerated (2 of 4,932 rows: be, lt `1.5..2.5`), and the Node `Intl.PluralRules` differential (STRICT) passes with 58,064 / 496 ruled drift / 0 findings. **Unicode 18.0.0 UAX #29/#14** (rhoella/rhoella-cldr#177): fixture to rhoella-cldr 0.2.54 (the GB9c rule 9.3 override), GB9c pins in `test_segmentation.py`, testsuite v0.1.25. **Trust signals** (rhoella/rhoella#466): `release.yml` attests `dist/*` (the wheels and sdist) with `actions/attest-build-provenance` (SLSA build provenance; the OIDC trusted-publish flow unchanged), `SECURITY.md`, `.github/workflows/scorecard.yml` (OpenSSF Scorecard, SARIF + publish results) and README badges. **Transforms 285 of 380** (rhoella/rhoella#470): UnicodeSet string elements (`{abc}`), `Any-Title`/`Title` (ICU TitlecaseTransliterator semantics), `\xHH` escapes, quoted backslashes and the width inverse; the transforms oracle is 137 cases / 20 lookups / 285-id list (sha256 `ae3d728e…`, was 119 / 19 / 265). **Render cycles and the aether key**: `_render_arg`'s message-reference arm mirrors the Rust cycle guard (a message reference inside a select selector or call argument that reaches itself on the stack falls back to `{id}` — `n = {n -> *[key] Value}` → `Value`), and `Rule.match` passes the end-of-text aether to the key forward match (`fa-fonipa-t-fa` boundary keys; rhoella/rhoella#479). The PyO3 core lock moves from rhoella 0.3.78 to **0.3.79** (the native route carries the plural laws, the cycle guard, transforms 285 and the rest of the wave), the fixture is **rhoella-cldr 0.2.56** (1,324 artifacts: `break-dfa.json` + the Unicode 18 LB12a override — all 22,655 UCD break tests pass with 0 ruled), and the vendored testsuite moves to **v0.1.30** (`core.json` 119 vectors incl. the selector-cycle cases; with the 0.3.79 core the parity vectors replay on the active engine, and the pure-Python `RULES` override table stays pinned to the pure engine).

## [v0.3.75](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.75) — 2026-12-31

The wave-3 Fluent and CLDR surfaces, and the core lock 0.3.78. Fluent `DATETIME` + extended `NUMBER` (rhoella/rhoella#441): `rhoella/numberfmt.py` and `rhoella/datefmt.py` extract the MF2 number/date engines (shared, MF2 462/462 stays green) and extend them with the Fluent pipelines — `DATETIME` registered in `Functions.DEFAULT` (ISO-8601 input, dateStyle/timeStyle, component skeletons, hour cycles, timeZoneName, fractional seconds, day periods, the `DATETIME()` fallback and the loud `CldrError`) and the full `NUMBER` options (signDisplay, significant digits, style percent/currency/unit with currencyDisplay/unitDisplay, notation scientific/engineering/compact with compactDisplay, numberingSystem, useGrouping); the 299-case oracle replays byte-identically (`test_fluent_functions.py`). Unicode text segmentation (rhoella/rhoella#442): `grapheme_boundaries`, `word_boundaries`, `sentence_boundaries`, `line_break_opportunities` (code point offsets) and `segment` over the sealed CLDR 49.1 rule chains and UCD 18.0.0 properties (`rhoella/segmentation.py`, shared `rhoella/unicode_set.py`), the 281-case oracle green. CLDR transforms and unit conversion (rhoella/rhoella#445): `transforms`, `transform_lookup`, `transliterate` (265 of 380 transforms) and `convert_unit`, `convert_unit_to_parts`, `convert_unit_to_preferred`, `unit_quantity` (`rhoella/transforms.py`, `rhoella/unit_conversion.py`), both oracles green (119 + 19 + 265 + 4 and 600 + 11 cases). The PyO3 core lock (`rust/Cargo.lock`) moves from rhoella 0.3.76 to 0.3.78 (the native route gains the new Fluent and CLDR surfaces from the core), the fixture is rhoella-cldr 0.2.52, and the vendored testsuite moves to v0.1.24 (`surfaces.json` regenerated — 146 Python exports, the 12 new rows filled).

## [v0.3.74](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.74) — 2026-12-31

Core lock 0.3.76 and the cross-leg surface parity matrix (rhoella/rhoella-rs#125, #127). The PyO3 core lock (`rust/Cargo.lock`) moves from rhoella 0.3.75 to 0.3.76 (the crate that ships the standalone `rhoella` CLI and `rhoella fmt`). The vendored testsuite moves to rhoella-testsuite v0.1.20 (`surfaces.json` — the cross-leg public surface parity matrix); `test_surface_parity.py` (in CI) diffs the package's exported functions against the matrix's `python` column and fails loudly on any surface added to or removed from a leg without the matrix. No Python source change.

## [v0.3.73](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.73) — 2026-12-30

Free-threaded CPython wheels (rhoella/rhoella-py#106): the PyO3 extension declares `Py_MOD_GIL_NOT_USED` (`#[pymodule(gil_used = false)]`) — importing `rhoella._native` on a free-threaded interpreter (3.14t+, PyO3 0.30's free-threaded floor) keeps the GIL disabled, and the pure-Rust calls (already `py.detach`) run truly in parallel. Release wheels beside the `cp310-abi3` set: `cp314t` (Linux x86_64/aarch64, macOS arm64/x86_64, Windows amd64) and the PEP 803 `abi3t` stable free-threaded ABI wheel (`abi3t-py315` crate feature, 3.15t+: Linux x86_64/aarch64, macOS arm64/x86_64, Windows amd64/arm64). The stable-ABI selection is a crate feature (`default = ["abi3-py310"]`; `--no-default-features` builds version-specific wheels). `test_freethreaded.py` verifies the GIL stays disabled after import and that two concurrent native calls run in parallel (a skip on standard GIL builds or single-core runners); a `free-threaded` CI job runs the suite under 3.14t, and a `free-threaded` wheels job builds + smokes each wheel under its own interpreter. `NativeBundle` stays thread-confined (`unsendable`, enforced by PyO3 at runtime); the CLDR state is behind its mutex.

## [v0.3.72](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.72) — 2026-12-30

The sealed fixture moves to rhoella-cldr 0.2.49 — baked JSON trees (rhoella/rhoella#440, the second slice of the zero-copy binary artifacts wave): `units/<locale>.bin`, `display-names/<locale>.bin`, `currencies/<locale>.bin`, `time-zones/<locale>.bin`, `calendars/<locale>.bin`, `rbnf/<locale>.bin` (96, 96, 96, 96, 96, 90) and `subdivision-names.bin` — 571 `json-tree-v1` binaries sealed beside the JSON sources in the family manifests' and the package manifest's `baked` map; the JSON artifacts stay the source and the fallback. The PyO3 core lock moves 0.3.74 -> 0.3.75 (rhoella/rhoella-rs#130): the native engine maps the tree binaries by reference through an mmap and reads each accessor's subtree by key path, materializing only the requested record; big-endian hosts serve the sealed JSON. No Python API change.

## [v0.3.71](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.71) — 2026-12-30

Behavior-suite skips closed (rhoella/rhoella#444, rhoella-testsuite v0.1.19). Message references isolate per the canonical upstream expectation: `bar = { foo } Bar` with `use_isolating=True` renders `\u2068Foo\u2069 Bar` (nested references compose), matching fluent.js; bare term references and string literals stay unisolated (the upstream Rust suites). `test_behavior.py` overrides the three upstream `skip: true` flags the engine now meets (`isolating.yaml`'s message-reference, date-typed variable and complex interpolation cases) and the two suite-level cyclic-selector flags, and gates the counts against the pin (175 pass, 4 skipped — a new skip fails the run). The vendored testsuite moves to v0.1.19 (`upstream/behavior/manifest.json`, rewritten `RUNTIME-CONTRACT.md`). The PyO3 core lock moves from rhoella 0.3.73 to 0.3.74 (the same isolation change in the core, and the MF2 number range bound fixing a fuzz-found formatter hang on huge exponents). Found by the `mf2` fuzz target in the same CI run: a number literal with a huge exponent (`22200846463E11031248`) expanded into an 11-million-digit plain decimal and hung the formatter (libFuzzer timeout). The number functions now bound the plain expansion — at most 1,000 integer digits and a scale of 1,000 — and report out-of-range operands as a bad operand (the literal-source fallback), in the reference and every port; three oracle cases and `tests/mf2.rs::huge_number_literals_are_bad_operands_not_hangs` pin it.

## [v0.3.70](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.70) — 2026-12-30

The sealed fixture moves to rhoella-cldr 0.2.48 — baked annotation maps (rhoella/rhoella#440, the first slice of the zero-copy binary artifacts wave): `annotations/<locale>.bin` and `annotations-derived/<locale>.bin` (155 binaries: 78 + 77 locales) are sealed in the manifests' `baked` map beside the JSON sources, which stay the source of truth and the fallback. The PyO3 core lock moves from rhoella 0.3.72 to 0.3.73 (rhoella/rhoella-rs#128): the native engine reads the annotation maps by reference through an mmap on little-endian hosts (binary-search lookup, no JSON parse); big-endian hosts, WebAssembly and a package without the binaries serve the sealed JSON. No Python API change.

## [v0.3.69](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.69) — 2026-12-30

The PyO3 binding releases the GIL around the pure-Rust computation (rhoella/rhoella-py#103). All 120 `#[pyfunction]`s take `py: Python<'_>` and wrap their body in `py.detach(|| …)` (PyO3 0.30's `Ungil` closure): the `&str` arguments stay valid because the caller frame holds the Python objects for the whole call, and the `PyErr` is built without the GIL. Heavy native calls — collation compare / sort key / search, MF2 parse / format, CLDR lookups, RBNF — now run concurrently across Python threads instead of serializing on the GIL; no signature or result changes. New `test_gil.py`: a helper thread runs while a long `collation_sort_key` call is in flight (the call is scaled to ≥ 0.2 s; skipped under 2 CPUs) and the detached result equals the sequential one; the CI and native wheel-smoke lists run it.

## [v0.3.68](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.68) — 2026-12-30

CLDR 49.1.0 and three new CLDR surfaces (rhoella/rhoella-cldr#167, rhoella/rhoella#435, #436, #437). The sealed fixture moves to rhoella-cldr 0.2.47 (CLDR 49.1.0; four `date-formats` skeleton weekday patterns fixed in de, de-AT, de-CH, pt). `subdivision_names(locale)` / `subdivision_name(code, locale)` (rhoella#435): the CLDR cldr-subdivisions-full display names through the subtag ladder — the record carries `names` (code → display name: `ad02` → "Canillo", `gbeng` → "England"; the full 5,425-name table on `en`, the localized entries the other locales define, 3 in most), `locale` and `inherited_from`; `None` for a locale the package carries no names for (bo, eo, nb, xh) or an unknown code. `number_patterns(locale)` (rhoella#436): the remaining number config beside `number_symbols` — `scientific_pattern` (`#E0`, `[#E0]`, `#`), the rational patterns (`rational_pattern` `{0}⁄{1}`, `rational_integer_pattern`, `rational_integer_pattern_alt`, `rational_usage`) and `misc_patterns` (`approximately`, `atLeast`, `atMost`, `range`). `locale_display_pattern(locale)` (rhoella#437): `locale_pattern` ("{0} ({1})"), `locale_separator` ("{0}, {1}") and `locale_key_type_pattern` ("{0}: {1}") from the display-names artifact. The PyO3 core lock moves from rhoella 0.3.70 to 0.3.72 (the same surfaces in Rust — the four new `_native` functions are in the routing table — and the baked UCA root falls back to the sealed JSON source on big-endian hosts); the native parity suite and the sweep (34 surfaces × 96 locales) cover them.

## [v0.3.67](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.67) — 2026-12-29

The PyO3 core lock moves from rhoella 0.3.69 to 0.3.70 — the catalog listing API (rhoella/rhoella-rs#117: `Bundle::message_ids` / `Bundle::message_attributes`). No Python API change.

## [v0.3.66](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.66) — 2026-12-29

The PyO3 core moves from rhoella 0.3.68 to 0.3.69 (rhoella/rhoella-rs#111, #112, #113, #114): tailored collation comparators keep only their weight deltas and share the root comparator's mmap, `verify()` parses-and-drops (no parsed cache), the parser allocation diet, and `tools/bench_refresh.rb`. No Python API change.

## [v0.3.65](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.65) — 2026-12-28

The PyO3 core moves from rhoella 0.3.67 to 0.3.68 — the baked UCA root reader (`collation/root.bin` read by reference through an mmap, JSON fallback; rhoella/rhoella#398); the lock adds `memmap2` (target-gated to non-wasm32). No Python API change.

## [v0.3.64](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.64) — 2026-12-28

The PyO3 core moves from rhoella 0.3.66 to 0.3.67 — the cold path (borrowing arguments, the linear first format, the allocation fixes) and the NFD tables replacing the `unicode-normalization` dependency (rhoella-rs#103, rhoella-ts#97). The lock drops `unicode-normalization` and `tinyvec`. No Python API change.

## [v0.3.63](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.63) — 2026-12-27

The official Unicode MessageFormat 2 conformance suite runs in the Python leg (rhoella/rhoella#411): `test_mf2_suite.py` replays `testsuite/mf2/*.json` — the vendored rhoella-testsuite v0.1.18 copy of `unicode-org/message-format-wg` `test/tests` at `f7de92a0593b`, 462 cases — with the suite's own assertions (`exp`, `expParts`, `expErrors` in order) and **462/462 pass** (259 string, 20 parts, 462 error assertions). The suite's test-only functions (`:test:function`, `:test:select`, `:test:format`) are object handlers passed through the existing `functions=` registry (the `resolve(operand, options, ctx)` contract with value hooks) — never in the library. The vendored testsuite moves to v0.1.18. No library change.

## [v0.3.62](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.62) — 2026-12-27

The PyO3 core moves from rhoella 0.3.64 to 0.3.65 — compiled CLDR plural rules in the Context layer (rhoella-rs#101): each locale's plural rules are parsed once into a condition tree and a category lookup walks it instead of re-parsing the rule strings per call (~30x faster rule evaluation). No Python API change.

## [v0.3.61](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.61) — 2026-12-27

MessageFormat 2 is now the full Unicode specification (rhoella/rhoella#405; the Ruby reference's `docs/messageformat2.md` is the contract). `rhoella.mf2_format(source, params, locale, functions, errors, bidi_isolation)` — now in its own module `rhoella.mf2` — implements the specification's ABNF grammar (unquoted literals and the full Unicode name classes, markup, attributes, the `s`/`o` whitespace rules with bidi marks, NFC name/key comparison), the data-model validation (`rhoella.Mf2DataModelError` with the specification's `type`; syntax errors stay `rhoella.Mf2SyntaxError`), `.match` pattern selection (exact numeric keys, CLDR plural/ordinal keywords, `select=plural|ordinal|exact`, catch-all precedence), the default function registry — `:string`, `:number` (intl-NumberFormat options and exact-`Fraction` rounding over the sealed CLDR number symbols/patterns), `:integer`, `:percent`, `:offset`, `:currency` (locale currency pattern, display forms, currency fraction digits), `:date`/`:time`/`:datetime` (ISO literals, CLDR date skeletons and calendar symbols), plus `:spellout`/`:ordinal` — `u:dir`/`u:id`, the Default Bidi Strategy (now the default; `bidi_isolation="none"` disables it), the specification's fallback shapes and the recoverable error list (`errors=` collects `rhoella.Mf2Issue`). New: `rhoella.mf2_format_parts(...)` (the structured parts). `test_mf2.py` replays the version-2 oracle (`fixtures/mf2-oracle.json`, 182 cases: `want`, `errors` in order, `parts`, data-model and syntax errors, `bidi_isolation`) — the Ruby reference passes 462/462 of the official unicode-org conformance suite on the same semantics.

## [v0.3.60](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.60) — 2026-12-25

The PyO3 core moves from rhoella 0.3.59 to **0.3.63** (`rust/Cargo.lock`; the manifest's caret requirement is unchanged): 0.3.60 adds the in-memory CLDR data source, 0.3.61–0.3.62 move the wasm crate to rhoella-ts and carry the crates.io metadata, and 0.3.63 is the Context architecture — Data and Context as explicit layers behind the one lock, cleared together on a source change. The fleet release audit (rhoella-testsuite `tools/release_audit.rb`) tolerates at most two patch releases of core-lock lag; the lock had been four behind. The binding source is unchanged; the whole test suite (53 files) passes on the rebuilt abi3 module and on the pure-Python engine; no Python API changes.

## [v0.3.59](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.59) — 2026-12-23

The Context architecture (owner ruling 2026-12-23): the module globals split into two explicit layers — `Data` (`rhoella/data.py`: the attached reader, the seals, the parsed artifacts, the verified punctuation profiles and the derived locale indexes, shared by identity across calls) and `Context` (`rhoella/context.py`: the RBNF rule-group cache compiled FROM the data — previously rebuilt per call, now cached). `set_cldr_data` / `load_cldr_data` / `clear_cldr_data` reset both layers together. `test_context_architecture.py` pins the contract (wired into CI); public API unchanged.

## [v0.3.58](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.58) — 2026-12-22

Prebuilt wheels for the platform matrix (the semalume shape): PyPI now serves `rhoella` wheels carrying the abi3 PyO3 extension (`rhoella._native`, CPython >= 3.10) for macOS universal2, manylinux2014 (x86_64, aarch64, armv7l, i686, ppc64le, s390x), musllinux_1_2 (x86_64, aarch64, armv7l, i686) and Windows (win32, win_amd64, win_arm64) — 14 platform wheels built with maturin in `wheels.yml`, beside the source distribution, from the single root `pyproject.toml` (the maturin build: the pure-Python package `rhoella/` plus the compiled extension, `module-name = "rhoella._native"`, `abi3-py310`). Each wheel installs with no Rust toolchain and is smoke-tested on its own platform against the installed wheel (native runners + Alpine for the musl wheels).

## [v0.3.57](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.57) — 2026-12-20

The concrete syntax tree and the incremental parser (rhoella/rhoella#271): `cst_parse(source)` is a lossless, span-carrying CST (contiguous entries: comment/blank trivia, message nodes with id/id_span/attributes, junk; code-point spans, 1-based line/column), `cst_print` round-trips, `CstStream` (feed/finish) is the incremental parser (chunk boundaries never split a node; the emitted entries equal `cst_parse` of the whole input), and `cst_diagnostics(source)` gives the parser's error records with line/column/span. `test_cst.py` replays the oracle (fixtures/cst-oracle.json: 39 fixtures + 11 chunked stream runs + 4 diagnostics).

## [v0.3.56](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.56) — 2026-12-20

Runtime collation options and collation search (rhoella/rhoella#270): `collation_sort_key(input, locale=None, options=None)` / `collation_compare(a, b, locale=None, options=None)` accept the runtime options — a dict of `strength`, `case_first`, `case_level`, `numeric`, `ignore_punctuation` (serialized to the rhoella 0.3.59 core) — and `collation_search(haystack, needle, locale=None, options=None)` returns the first match as `(start, end)` code-point offsets or None. `test_collation_options.py` replays the ICU-gated oracle (fixtures/collation-options-oracle.json: 12 option sets x 1,540 pairs + 16 search vectors); the PyO3 binding pins rhoella 0.3.59.

## [v0.3.55](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.55) — 2026-12-19

MessageFormat 2 — the v1 core subset (rhoella/rhoella#269): `mf2_format(source, params=None, locale="en-US")` and `Mf2SyntaxError` — patterns, escapes, placeholders, `.input`/`.local` declarations, the mapped `:number`/`:string`/`:spellout`/`:ordinal` registry and the fallbacks. `test_mf2.py` replays the 67-case oracle (`fixtures/mf2-oracle.json`).

## [v0.3.54](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.54) — 2026-12-19

Differential fuzzing (rhoella/rhoella#264): `test_fuzz_corpus.py` (the reference-generated corpus: construction errors, has_message answers, format results) and `test_cldr_sweep.py` (31 locale surfaces × 96 baked locales). Fixes found by the fuzzer: an empty string literal beside text (`m = a { "" }`) crashed the parser (`IndexError` in `_merge_adjacent_text`); and the construction-error list now records every junk line separately (the reference's shape) rather than coalescing a consecutive junk run into one record.

## [v0.3.53](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.53) — 2026-12-19

The rgScope supplemental (rhoella/rhoella#261): `rg_scope()` returns the 16 ordered rgPath XPath declarations from the CLDR repository's supplemental rgScope.xml (an XML-only supplemental, not projected into cldr-json). Fixture to rhoella-cldr v0.2.41; the PyO3 binding to rhoella 0.3.54; the rg-scope oracle pins the surface.

## [v0.3.52](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.52) — 2026-12-19

The numbers.json families (rhoella/rhoella#254, #260, #262): `compact_decimal_formats(locale)` returns the short/long compact decimal magnitude maps; `compact_decimal_pattern(locale, magnitude, count="other", style="short")` one pattern (the count falls back to other; `en` 1000 short -> "0K", `fr` 1000 long count "1" -> "mille"; None for an unknown style, magnitude or locale); `currency_spacing(locale)` the before_currency / after_currency rules; `number_symbols_for(locale, numbering_system="latn")` the per-numbering-system symbol record (`ar`/`arab`, `hi`/`deva`, `zh`/`hanidec`, ...). Fixture to rhoella-cldr v0.2.40; the PyO3 binding to rhoella 0.3.53; the 738-case numbers-families oracle pins the surface.

## [v0.3.51](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.51) — 2026-12-19

The cldr-misc families (rhoella/rhoella#255-#259): `locale_layout(locale)` returns the locale's text-direction facts (`character_order` left-to-right / right-to-left, `line_order` top-to-bottom) through the subtag ladder; `context_transforms(locale)` / `context_transform(locale, usage, context)` the usage -> context -> transform maps (`fr` languages/ui_list_or_menu -> "titlecase-firstword"; the data-less locales take `{}`); `character_labels(locale)` / `character_label(locale, key)` / `character_label_pattern(locale, key)` the character-label maps (`digits` -> "digit", `strokes_count_one` -> "{0} stroke"); `typographic_names(locale)` / `typographic_name(locale, code)` the axis/style/feature names (`ital` -> italic, `ital-subtype-1` -> cursive, `de` -> "Kursivstellung"); `exemplar_characters(locale)` the characters record. Fixture to rhoella-cldr v0.2.39; the PyO3 binding to rhoella 0.3.52; the 3,681-case cldr-misc oracle pins the surface.

## [v0.3.50](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.50) — 2026-12-18

The last extension surfaces (rhoella/rhoella#248-#251): `locale_keywords(locale)` parses the BCP 47 `-u-` extension; `segmentations(locale)` / `sentence_suppressions(locale)` read the segmentation metadata; `unit_gender(unit, locale, form)` and `unit_grammatical_pattern(unit, count, locale, form, grammatical_case)` expose the units grammatical variants; `emoji_derived_annotation(emoji, locale)` / `emoji_derived_annotations(locale)` the derived emoji annotation maps (77 locales, per-key ladder fallback). Fixture to rhoella-cldr v0.2.38; the PyO3 bridge through the Rust core 0.3.51; the 123-case extensions oracle (`test_extensions.py`) pins the surface and runs in CI.

## [v0.3.49](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.49) — 2026-12-18

The person names (rhoella/rhoella#245): `person_names(locale)` returns the locale's personNames record through the subtag ladder — `givenFirst` / `surnameFirst` lists, formality, length, space replacements, initial patterns, the `personName` graph and `sampleName`; `person_name_order(locale)` the locale's default name order (`givenFirst` or `surnameFirst`); `person_name_pattern(locale, order=..., length=..., usage=..., formality=...)` one pattern from the graph (defaults: the locale's order / length / formality, the `referring` usage). Fixture to rhoella-cldr v0.2.37; the PyO3 bridge through the Rust core 0.3.50; the 287-case oracle (`test_person_names.py`) pins the surface and runs in CI.

## [v0.3.48](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.48) — 2026-12-18

The BCP 47 keyword registry and the subdivision/zone aliases (rhoella/rhoella#242): `bcp47_keyword(key)` returns one extension keyword record (description, optional alias/value_type, the value table — `ca` → calendar: `buddhist` "Thai Buddhist calendar", `gregory` alias `gregorian`; `m0` the transform mechanism) across the `u` and `t` tables, `bcp47_keywords()` the whole baked registry (29 `u` keys, 8 `t` keys, 1,080 values). `subdivision_alias(code)` returns the subdivision alias record (`cn11` → `cnbj`, `lud` → `lucl ludi lurd luvd luwi`) and `zone_alias(zone_id)` the time zone alias record (`Africa/Timbuktu` → `Africa/Bamako`, `CST6CDT` → `America/Chicago`); `None` for unknown codes. Fixture to rhoella-cldr v0.2.36; the PyO3 bridge through the Rust core 0.3.49; the 232-case oracle (`test_bcp47.py`) pins the surface and runs in CI.

## [v0.3.47](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.47) — 2026-12-18

The emoji annotations (rhoella/rhoella#239): `emoji_annotations(locale)` returns the locale's annotation map through the subtag ladder (the 78 baked CLDR annotation locales; 65 complete 1,975-entry maps and 13 partial override maps — `en-AU` 310, `en-001` 492, `de-CH` 188, `es-419` 1,405; `en-US` → `en`, `de-AT` → `de`; `None` for `bo`, `eo`, `nb-NO`, `xx`). `emoji_annotation(emoji, locale)` returns one emoji's `{"default": [keywords…], "tts": [name]}` record with per-key ladder fallback (the locale's own map first, then its parent subtag maps: `😀` in `en-AU` → `en`; `😃` → the `en-AU` override) and `None` for an unknown emoji. Fixture to rhoella-cldr v0.2.35; the PyO3 bridge through the Rust core 0.3.48; the 385-case oracle (`test_annotations.py`) pins the surface and runs in CI.

## [v0.3.46](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.46) — 2026-12-18

The grammatical features (rhoella/rhoella#236): `grammatical_features(locale)` returns the locale's nominal grammatical-feature record — `grammatical_case` (`de` → nominative genitive dative accusative; `ru` → 8 cases), `grammatical_gender` (`de` → masculine feminine neuter), `grammatical_definiteness` (`he` → definite indefinite construct), and the `units` scope restricted lists (`ru` units → nominative accusative dative genitive prepositional instrumental) — through the locale ladder; `None` for an unknown locale, `{}` for the twelve featureless locales (`en`, `ja`, `zh`, …). `grammatical_derivations(locale)` returns the `derive_compound`/`derive_component` rules (the `de`/`fr` own records, else the root `und` record), `person_list_gender(locale)` the gender-list policy (`neutral`/`mixedNeutral`/`maleTaints`), and `grammatical_data()` the whole baked record (61 locales, 3 derivations, 55 person-list entries). Fixture to rhoella-cldr v0.2.34; the PyO3 bridge through the Rust core 0.3.47; the 154-case oracle (`test_grammatical_features.py`) pins the surface and runs in CI.

## [v0.3.45](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.45) — 2026-12-18

The language matching (rhoella/rhoella#233): `language_match_distance(desired, supported)` returns the TR35 §4.4 matching distance between two locale ids — `en-AU` → `en-GB` 3, `en-US` → `en-GB` 5, `es-419` → `es-419` 0, `zh-Hant` → `zh-Hans` 54, `nb` → `no` 1, `ja-Hrkt` → `ja-Jpan` 5, `und` → `en` 134 — over the whole 381-rule `languageMatch` table (paradigm locales, match variables with `+`/`-` membership and `$!` negation, wildcard patterns, oneway rules, level by dash count). `language_matching()` returns the sealed artifact (381 rules, 6 paradigm locales, 4 match variables with expanded regions). Fixture to rhoella-cldr v0.2.33; the PyO3 bridge through the Rust core 0.3.46; the 2,601-case oracle (`test_language_matching.py`) pins the surface and runs in CI.

## [v0.3.44](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.44) — 2026-12-18

The character fallbacks (rhoella/rhoella#230): `character_fallback(code)` returns the ordered substitute strings for a `U+XXXX` code point — `U+00AD` → `-`, `U+2015` → `—` then `-`, `U+00A9` → `(C)`, `U+058F` → `AMD`, `U+FF9E` → `゛`, `U+3000` → two spaces, `U+20B5` → `¢`, `Ȼ`, `GHS`; `None` for an unknown code point. `character_fallbacks()` returns the whole 169-entry map (179 substitute strings). Fixture to rhoella-cldr v0.2.32; the PyO3 bridge through the Rust core 0.3.45; the 173-case oracle (`test_character_fallbacks.py`) pins the surface and runs in CI.

## [v0.3.43](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.43) — 2026-12-18

The subdivision containment (rhoella/rhoella#227): `subdivision_contains(code)` returns a container's contained subdivision codes — `GB` → `gbeng gbnir gbsct gbwls`; `US` → 57 subdivisions; the nested `aznx` → `azbab azcul azkan aznv azord azsad azsah azsar`; `None` for an unknown code. `subdivision_container(code)` returns the unique container of a subdivision (`usak` → `US`; `azbab` → `aznx`; `aznx` → `AZ`; `None` for a code no container carries) and `subdivision_containment()` the whole 413-container map (5,046 subdivisions). Fixture to rhoella-cldr v0.2.31; the PyO3 bridge through the Rust core 0.3.44; the 5,464-case oracle (`test_subdivision_containment.py`) pins the surface and runs in CI.

## [v0.3.42](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.42) — 2026-12-18

The Windows time zone mapping (rhoella/rhoella#224): `windows_zone(windows_id, territory="001")` returns the IANA time zone ids for the territory — the zone's territory entry when present (`Eastern Standard Time` / `CA` → `America/Toronto`, `America/Iqaluit`; `US` → `America/New_York`, `America/Detroit`, …), else the `001` default (`Eastern Standard Time` → `America/New_York`); `None` for an unknown Windows zone name. `windows_zones()` returns the whole 142-zone registry (505 territory entries), and `windows_zone_name(iana_id)` the reverse — the Windows zone name for an IANA id (`America/New_York` → `Eastern Standard Time`; `None` unknown). Fixture to rhoella-cldr v0.2.30; the PyO3 bridge through the Rust core 0.3.43; the 1,102-case oracle (`test_windows_zones.py`) pins the surface and runs in CI.

## [v0.3.41](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.41) — 2026-12-18

The territory containment (rhoella/rhoella#221): `territory_containment(code)` returns the container record — `contains`, the `grouping` / `deprecated` status child lists and `is_grouping` on the six grouping containers (`003`, `202`, `419`, `EU`, `EZ`, `UN`) — from the 35-container hierarchy (`001` World → `019 002 150 142 009`; `021` Northern America → `BM CA GL PM US`); `territory_contains(code)` returns its `contains` list; `territory_containers(code)` the inverse — the containers whose `contains` lists include the code, sorted (`US` → `021`, `UN`; `005` → `019`, `419`). Fixture to rhoella-cldr v0.2.29; the PyO3 bridge through the Rust core 0.3.42; the 371-case oracle (`test_territory_containment.py`) pins the surface and runs in CI.

## [v0.3.40](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.40) — 2026-12-17

The numbering systems (rhoella/rhoella#218): `numbering_system(code)` returns the registry record — `{"type": "numeric", "digits": "0123456789"}` (`latn`, `arab` → `٠١٢٣٤٥٦٧٨٩`, the astral-plane systems `adlm`/`ahom`/…) or `{"type": "algorithmic", "rules": "roman-upper"}` (`roman`, `hans` → `zh/SpelloutRules/spellout-cardinal`, …) — from the 97-system registry (`numbering_systems()`: 78 numeric, 19 algorithmic); `default_numbering_system(locale)` returns the locale's default numbering-system id (`bn` → `beng`, `fa` → `arabext`, `mr` → `deva`, `my` → `mymr`; others `latn`) and `other_numbering_systems(locale)` the `native`/`traditional`/`finance` map (`zh` → native `hanidec`, traditional `hans`, finance `hansfin`) — through the subtag ladder, `None` for unknown. Fixture to rhoella-cldr v0.2.28; the PyO3 bridge through the Rust core 0.3.41; the 312-case oracle (`test_numbering_systems.py`) pins the surface and runs in CI.

## [v0.3.39](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.39) — 2026-12-17

The locale aliases (rhoella/rhoella#215): `canonical_locale(locale="en-US")` returns the canonicalized locale id per TR35 Annex C — the canonical syntax (case, variant order, the initial script subtag), the BCP47 legacy-rule replacement (`i-mingo` → `see-x-i-mingo`, `zh-cmn-Hans` → `zh-Hans`, `no-bok` → `nb`), the ordered Alias Rules loop (`iw` → `he`, `sh` → `sr-Latn`, `en-UK` → `en-GB`, `zh-guoyu` → `zh`, `heploc` → `alalc97`) and the Territory Exception (a multi-replacement territory resolves via the language's likely territory — `ru-SU` → `ru-RU`, `en-SU` → `en-RU`). Fixture to rhoella-cldr v0.2.27; the PyO3 bridge through the Rust core 0.3.40; the 891-case oracle (`test_locale_aliases.py`) pins the surface and runs in CI.

## [v0.3.38](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.38) — 2026-12-17

The measurement vocabulary (rhoella/rhoella#212): `measurement_data(locale="en-US")` reads the territory-resolved measurementData record — `region`, `measurement_system` (`metric`/`US`/`UK`), `temperature_system` (the temperature-category override where CLDR gives one) and `paper_size` (`A4`/`US-Letter`) — through the locale ladder; None for a locale the package lacks. Fixture to rhoella-cldr v0.2.26; the PyO3 bridge through the Rust core 0.3.39; the 105-case oracle (`test_measurement_data.py`) pins the surfaces and runs in CI.

## [v0.3.37](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.37) — 2026-12-17

The likely subtags (rhoella/rhoella#209): `maximize_locale(locale="en-US")` returns TR35's Add Likely Subtags — the most likely full lang-Script-Region form (`zh-TW` → `zh-Hant-TW`, `und-Arab-AF` → `fa-Arab-AF`, `en-ZZ` → `en-Latn-US`; None when no lookup entry matches) — and `minimize_locale(locale="en-US", favor="region")` the reverse (Remove Likely Subtags; `"script"` flips the trial order; an unknown favor is loud). Fixture to rhoella-cldr v0.2.25; the PyO3 bridge through the Rust core 0.3.38; the 1,156-case oracle (`test_likely_subtags.py`) pins the surfaces and runs in CI.

## [v0.3.36](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.36) — 2026-12-17

The parent locales (rhoella/rhoella#206): `parent_locale(locale="en-US")` returns the CLDR parent of a locale per the TR35 inheritance — the explicit parentLocale override when one is registered (`en-AU` → `en-001`, `zh-Hant-MO` → `zh-Hant-HK`, `hi-Latn` → `en-IN`), else the nonlikelyScript rule (`ru-Latn` → `und`), else the default truncation (`en-Latn-US` → `en-Latn`, `en` → `und`); always a string. `collation_parent(locale)` reads the collation-component overrides (`yue` → `zh-Hant`) or None. Fixture to rhoella-cldr v0.2.24; the PyO3 bridge through the Rust core 0.3.37; the 359-case oracle (`test_parent_locales.py`) pins the surfaces and runs in CI.

## [v0.3.35](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.35) — 2026-12-17

The unit preferences (rhoella/rhoella#202): `unit_preferences(locale="en-US")` reads the territory-resolved record — category → usage → ranked unit list (`{"unit", "geq"}`) — for 15 categories and 41 category-usage pairs, and `unit_preference(category, locale="en-US", usage="default")` returns one ranked list. A usage name the record lacks truncates at the last dash toward `"default"` (TR35: `land-agriculture-grain` → `land`); an unknown category is loud; an unknown locale is None. Fixture to rhoella-cldr v0.2.23; the PyO3 bridge through the Rust core 0.3.36; the 3,972-case oracle (`test_unit_preferences.py`) pins the surfaces and runs in CI.

## [v0.3.34](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.34) — 2026-12-17

The day-period rules (rhoella/rhoella#199): `day_period_rules(locale="en-US")` reads the `{format, selection}` rule table record, and `day_period(time, locale="en-US", type="format")` maps a `"HH:MM"` 24-hour time to its day period — the fixed `at` points first (noon, midnight), then the covering `from`/`before` interval (midnight-spanning allowed); a locale without a rule table (or an unknown locale) takes the TR35 fallback: `am` before 12:00, `pm` from 12:00. Fixture to rhoella-cldr v0.2.22; the PyO3 bridge through the Rust core 0.3.35; the 1,523-case oracle (`test_day_periods.py`) pins the surfaces and runs in CI.

## [v0.3.33](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.33) — 2026-12-17

The supplemental calendar vocabulary (rhoella/rhoella#196): `calendar_preference(locale="en-US")` reads the territory's ordered list of commonly used CLDR calendars, and `time_data(locale="en-US")` reads the hour-cycle preference record — `preferred` (the `j` symbol's hour cycle) and `allowed` (the tokens in preference order). None for a locale the package lacks. Fixture to rhoella-cldr v0.2.21; the PyO3 bridge through the Rust core 0.3.34; the 210-case oracle (`test_calendar_supplemental.py`) pins the surfaces and runs in CI.

## [v0.3.32](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.32) — 2026-12-16

The currency fraction metadata (rhoella/rhoella#193): `currency_fraction(code)` reads the resolved fraction record for a currency — `digits`, `rounding`, `cash_digits`, `cash_rounding` (TR35's defaults applied: the cash fields fall to the regular values). A code the table does not list falls to the default record (digits 2, rounding 0); never None. Fixture to rhoella-cldr v0.2.20; the PyO3 bridge through the Rust core 0.3.33; the 82-case oracle (`test_currency_fractions.py`) pins the surface and runs in CI.

## [v0.3.31](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.31) — 2026-12-16

The week data vocabulary (rhoella/rhoella#190): `week_data(locale="en-US")` reads the resolved weekData record for a locale — `region` (the explicit region subtag, else the likelySubtags region, else `001`), `first_day`, `min_days`, `weekend_start`, `weekend_end` (the territory tables over the `001` defaults) and `week_of_preference` (the language-keyed designation order). None for a locale the package lacks. Fixture to rhoella-cldr v0.2.19; the PyO3 bridge through the Rust core 0.3.32; the 105-case oracle (`test_week_data.py`) pins the surface and runs in CI.

## [v0.3.30](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.30) — 2026-12-16

The plural ranges vocabulary (rhoella/rhoella#187): `plural_range(start, end, locale="en-US")` reads the TR35 plural-ranges table — a <start, end> plural-category pair maps to the category of the range ("1–2 days": one+other → other in en; ru one+few → few). Each of start/end is a number (the category derives through the plural rules) or a category name; a pair the table omits — or a locale the table lacks — falls to the TR35 default: the end category. Never None; an unknown category name raises `CldrError`. Fixture to rhoella-cldr v0.2.18; the PyO3 bridge builds against the Rust core 0.3.31; the 4,932-case oracle (`test_plural_ranges.py`) pins the surface and runs in CI.

## [v0.3.29](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.29) — 2026-12-16

The time zone names vocabulary (rhoella/rhoella#184): `time_zone_name(zone, locale = "en-US", width = "long", kind = "generic")` — the zone's own table name when the locale carries one (CLDR 49: Etc/UTC), else the name of the zone's current metazone; `time_zone_exemplar_city(zone, locale="en-US")`; `metazone_name(metazone, locale="en-US", width="long", kind="generic")`; `time_zone_formats(locale="en-US")`; and `time_zone_metazone(zone)` (the derived current zone → metazone map, 415 zones). Widths `long`/`short`, kinds `generic`/`standard`/`daylight`; an unknown width or kind raises `CldrError`, an unknown zone/locale/metazone returns None. Fixture to rhoella-cldr v0.2.17; the PyO3 bridge builds against the Rust core 0.3.30; the 8,197-case oracle (`test_time_zones.py`) pins the surface and runs in CI.

## [v0.3.28](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.28) — 2026-12-16

The non-gregorian calendars (rhoella/rhoella#169): `calendar_symbols(locale, calendar="gregorian")` reads any of the seventeen baked CLDR calendars — gregorian plus the sixteen non-gregorian calendars (`buddhist`, `chinese`, `coptic`, `dangi`, `ethiopic`, `ethiopic-amete-alem`, `hebrew`, `indian`, `islamic`, `islamic-civil`, `islamic-rgsa`, `islamic-tbla`, `islamic-umalqura`, `japanese`, `persian`, `roc`) — each a months/days/dayPeriods/quarters/eras table; the default stays gregorian. An unknown calendar name raises `CldrError` (`unknown calendar "mayan" (gregorian, …)`); a locale the package lacks returns None. Fixture to rhoella-cldr v0.2.16; the PyO3 bridge builds against the Rust core 0.3.29 (`calendar_symbols(locale, calendar)`); the 1,836-case oracle (`test_calendar.py`) pins the surface and runs in CI.

## [v0.3.27](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.27) — 2026-12-15

The RBNF fraction subset (rhoella/rhoella#170): `spellout` / `ordinal` accept decimals (canonical decimal text or a finite float) via the evaluator's fraction rules — the `x.x` improper and `0.x` proper rules render the integral part, the fraction digits, decimal patterns and referenced fraction rule sets; a ruleset with no fraction rule is loud (`no fraction rule for … in … (x.x, 0.x or x.0)`). The PyO3 bridge builds against the Rust core 0.3.28 (`spellout_decimal` / `ordinal_decimal`); the 5,360-case oracle (`test_rbnf_fractions.py`) pins the surface and runs in CI.

## [v0.3.26](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.26) — 2026-12-15

The composed-unit vocabulary (rhoella/rhoella#168): `unit_sequence(items, locale, form)` composes already-localized unit quantities over the locale's unit listPattern at the width the form names (long → `unit`, short → `unit-short`, narrow → `unit-narrow`; the list law's `", "` join on a locale miss); `duration_pattern(kind, locale)` reads the durationUnit patterns (hm/hms/ms → “h:mm”/“h:mm:ss”/“m:ss”); `coordinate_unit_name(locale, form)` and `coordinate_unit_pattern(direction, locale, form)` read the coordinateUnit display names and the east/north/south/west templates. Quiet None lookups; loud for an unknown form, duration type, or direction. Fixture to rhoella-cldr v0.2.15; the PyO3 bridge through the Rust core 0.3.27; the 882-case oracle (`test_mixed_units.py`). Also wires the missed wave tests (date intervals, list styles, display kinds, number format) into CI.

## [v0.3.25](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.25) — 2026-12-15

The display-name setting vocabulary (rhoella/rhoella#171): `display_name` gains the `key`/`type` kinds (BCP 47 extension-key names; compound `key@value` type names through the nested types map) and `rhoella.code_pattern(kind, locale)` reads the “Language: {0}” templates — the `{0}` stays the host’s to fill. Quiet None lookups; loud for an unknown kind. Fixture to rhoella-cldr v0.2.14; the PyO3 bridge through the Rust core 0.3.26; the 306-case oracle (`test_display_kinds.py`).

## [v0.3.24](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.24) — 2026-12-15

The list-pattern width variants (rhoella/rhoella#167): `rhoella.list(items, locale, conj, style)` accepts `style: "short"` / `"narrow"` beside `"standard"` — CLDR's width tables (`"A, B, & C"` for en standard-short; ja's corner comma survives its short form), with a locale lacking the variant falling to the conjunction's base type, then to the bare `", "` join. The loud contract widens in place. Fixture to rhoella-cldr v0.2.13; the PyO3 bridge through the Rust core 0.3.25; the 855-case oracle (`test_list_styles.py`).

## [v0.3.23](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.23) — 2026-12-15

The date interval formats (rhoella/rhoella#166): `rhoella.date_interval_patterns(locale, skeleton)`, `rhoella.date_interval_pattern(locale, skeleton, greatest_difference)` (a difference the skeleton lacks resolves to the locale's `intervalFormatFallback`), and `rhoella.interval_format_fallback(locale)` — the pure reader over the bundled fixture (synced to rhoella-cldr v0.2.12, 935 artifacts) and the PyO3 bridge through the Rust core 0.3.24, pinned by the 1,692-case oracle (`test_date_intervals.py`).

## [v0.3.22](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.22) — 2026-12-14

Exposes `rhoella.punctuation_resolve(locale, script=None, region=None)` and `rhoella.punctuation_metadata(...)` (rhoella/rhoella#162): silent-None structural identity resolution over the bundled profiles — the tag's own script/country win, then the region argument (bare ISO 3166-1 / UN M.49 code or a full tag), then a bare script argument; a single country-agnostic candidate resolves whether or not a script was stated; ambiguous and script-crossing tags return `None` without raising or warning.

## [v0.3.21](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.21) — 2026-12-14

Re-embeds the bundled punctuation family from `rhoella-testsuite v0.1.17` (`rhoella/rhoella#162`): adds the `reading_comma` role across all 11 profiles and updates scriptful `structured_match` lookup vectors.

## [v0.3.20](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.20) — 2026-12-14

Re-embeds the bundled punctuation family (`rhoella/punctuation_profiles/`) from `rhoella-testsuite v0.1.16` (`rhoella/rhoella#158`): every profile variant binds the full consumer role vocabulary explicitly (`pause`, `range`, `dash`, `ellipsis`, `boundary_spacing`) with explicit `null` wherever a tradition lacks a construct.

## [v0.3.19](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.19) — 2026-12-13

The calendar and number families **complete** (rhoella-cldr 0.2.11): `calendar_symbols` gains **quarters** and **eras**; the derived `number_format` record gains **`patterns.percent`** and **`patterns.currency`** (the `¤` placeholder stays the host's to fill) — completing the plurimath migration's reader surface. `test_number_format.py` consumes the reference's 25-record oracle; the PyO3 core moves to rhoella **0.3.20**; the shared cldr-oracle's calendar section regenerates.

The pause role vocabulary completes (rhoella#134, rhoella-testsuite **v0.1.15**): the bundled punctuation family re-embeds — every profile's every variant binds the full core set with the running/itemized enumeration split. CI pins the snapshot at v0.1.15.

## [v0.3.18](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.18) — 2026-12-13

The relative-date vocabulary: `date_field_name`, `relative_date` and `relative_time_pattern` read the sealed package's new `date-fields/<locale>.json` family (rhoella-cldr **0.2.10**) — field display names ("day" / "jour"), the exact relatives ("today" / "yesterday" / "tomorrow"; fr reaches ±2 with "avant-hier" and "après-demain"), and the future/past relative-time patterns ("in {0} days" / "{0} days ago", per plural category). Rhoella owns the PATTERNS: a relative-time pattern's `{0}` stays the host's to fill. A locale the package lacks is `None` through the subtag ladder; an unknown field, category or direction is a loud CldrError; an offset the locale lacks an exact form for is a lookup miss; and a field that structurally carries no relative-time patterns (weekday is name-only in CLDR) is loud with the reference's message, never silently empty.

The PyO3 crate moves from rhoella 0.3.18 to **0.3.19** and gains the three functions. The new `test_date_fields.py` runs the 2,958-case oracle generated by the reference's `tools/date_fields_oracle.rb`; `test_native_cldr.py` carries the binding-vs-host battery and the routing-table entries. Fixtures re-sync to the v0.2.10 bake.

## [v0.3.17](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.17) — 2026-12-13

The date/time format patterns: `date_pattern(locale, kind, format)` and `date_skeleton(locale, skeleton)` read the sealed package's new `date-formats/<locale>.json` family (rhoella-cldr **0.2.9**) — the twelve standard patterns (date / time / datetime × full / long / medium / short) and the `availableFormats` skeleton map ("yMd" → "M/d/y", ICU's skeleton API surface). Rhoella owns the PATTERNS: a datetime pattern composes date and time through `{1}`/`{0}`, which stay the host's to fill. A locale the package lacks is `None` through the subtag ladder; an unknown kind or width is a loud CldrError.

The PyO3 crate moves from rhoella 0.3.17 to **0.3.18** and gains the two functions. The new `test_date_formats.py` runs the 625-case oracle generated by the reference's `tools/date_formats_oracle.rb`; `test_native_cldr.py` carries the binding-vs-host battery and the routing-table entries. Fixtures re-sync to the v0.2.9 bake.

## [v0.3.16](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.16) — 2026-12-13

The currency vocabulary: `currency_name`, `currency_symbol` and `currency_pattern` read the sealed package's new `currencies/<locale>.json` family (rhoella-cldr **0.2.8**, 306 ISO-4217 codes per locale) — display names ("dollar des États-Unis"), the standard and narrow symbols ("$US" / "$"), and the per-plural-category amount patterns composed as `{0} <name>`. The units family's contract holds: the `{0}` stays the host's to fill, a locale the package lacks is `None` through the subtag ladder, and an unknown form or category and a currency the package does not carry are loud CldrErrors. CLDR's own symbol fallback laws apply: a missing narrow symbol takes the standard one, and a currency CLDR ships no symbol for (TRY and RUB lost theirs) resolves to its ISO-4217 code, as ICU does.

The PyO3 crate moves from rhoella 0.3.16 to **0.3.17** and gains the three functions. The new `test_currency.py` runs the 3,900-case oracle generated by the reference's `tools/currency_oracle.rb`; `test_native_cldr.py` extends with the binding-vs-host battery. Fixtures re-sync to the v0.2.8 bake.

## [v0.3.15](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.15) — 2026-12-12

The RBNF ruleset surface: `rbnf_rulesets(locale)` discovers what a locale's baked rules carry — the public rulesets (the single-`%` entries of SpelloutRules/OrdinalRules with the prefix stripped, the names `spellout`/`ordinal` accept) and the roles map (the citation cardinal/ordinal, None where CLDR has none — 12 locales carry no spellout-ordinal). Private `%%` rulesets stay out: mid-word glue that renders nonsense on direct entry. A locale the package lacks raises CldrError; a fractional number carries the reference's message ("not an integer: 1.5" — the pure evaluator's wording is aligned too). The PyO3 crate moves from rhoella 0.3.15 to **0.3.16** and gains `rbnf_rulesets` — and `delimiters`, so the delimiters family finally routes native (the host function was pure-only). The table-returning native routes (calendar_symbols, number_symbols, number_format included) all go through the typed-error wrapper, so a native CldrError arrives as the class, not a raw RuntimeError. The new oracle (`test_rbnf.py`, 14,920 cases from the reference's `tools/rbnf_oracle.rb`) matches the reference across all 90 baked rbnf locales; `test_native_cldr.py` now asserts the routing table — every surface whose host export routes native exists on the _NATIVE module.

## [v0.3.14](https://github.com/rhoella/rhoella-py/releases/tag/v0.3.14) — 2026-12-12

The units vocabulary lands: `unit_name`, `unit_pattern` and `unit_compound_pattern` expose the sealed package's `units/<locale>.json` — unit display names across the long/short/narrow forms, per-count patterns whose count derives the plural category through the package's rules (a numeric count, or a direct category name), and the per/times/power2/power3 compound patterns (the powers counted). The subtag ladder resolves through `inherited_from`; a locale the package lacks is `None` (`no` → `None` — the package carries nb), while an unknown form, compound, category, or a unit the package does not carry is a loud `CldrError` — no English fallback. The PyO3 crate moves from rhoella 0.3.14 to **0.3.15**, so the native lane carries the same surface; the new oracle suite (`test_units.py`, 7,882 cases generated by the reference's `tools/units_oracle.rb`) runs the pure readers, and `test_native_cldr.py` covers the binding.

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


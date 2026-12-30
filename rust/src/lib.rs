//! The rhoella Rust core, bound for Python (PyO3) — rhoella#31/#32.
//! One engine implementation; byte-identity by construction.

use pyo3::prelude::*;

/// The UCA sort key bytes for one string under the locale's collation
/// (root when `locale` is None) — the sealed tailoring resolved through
/// the subtag ladder (rhoella#38).
#[pyfunction]
fn collation_sort_key(py: Python<'_>, input: &str, locale: Option<&str>) -> PyResult<Vec<u8>> {
    py.detach(|| {
        rhoella::cldr_data::collation_sort_key(input, locale).map_err(|e| {
            PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(format!("{}", e))
        })
    })
}

/// Byte-level collation of two strings: -1 / 0 / 1 under the locale's
/// collation (root when `locale` is None).
#[pyfunction]
fn collation_compare(py: Python<'_>, a: &str, b: &str, locale: Option<&str>) -> PyResult<i8> {
    py.detach(|| {
        use std::cmp::Ordering;
        rhoella::cldr_data::collation_compare(a, b, locale)
            .map(|order| match order {
                Ordering::Less => -1,
                Ordering::Equal => 0,
                Ordering::Greater => 1,
            })
            .map_err(|e| {
                PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(format!("{}", e))
            })
    })
}

fn parse_collation_options(options: Option<&str>) -> PyResult<rhoella::CollationOptions> {
    match options {
        None => Ok(rhoella::CollationOptions::default()),
        Some(json) => rhoella::CollationOptions::from_json_str(json)
            .map_err(PyErr::new::<pyo3::exceptions::PyValueError, _>),
    }
}

/// The UCA sort key bytes under the runtime collation options
/// (rhoella/rhoella#270): `options` is the JSON options object
/// ({strength, case_first, case_level, numeric, ignore_punctuation}).
#[pyfunction]
fn collation_sort_key_with(
    py: Python<'_>,
    input: &str,
    locale: Option<&str>,
    options: Option<&str>,
) -> PyResult<Vec<u8>> {
    py.detach(|| {
        let opts = parse_collation_options(options)?;
        rhoella::cldr_data::collation_sort_key_with(input, locale, &opts).map_err(|e| {
            PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(format!("{}", e))
        })
    })
}

/// Byte-level collation under the runtime collation options.
#[pyfunction]
fn collation_compare_with(
    py: Python<'_>,
    a: &str,
    b: &str,
    locale: Option<&str>,
    options: Option<&str>,
) -> PyResult<i8> {
    py.detach(|| {
        use std::cmp::Ordering;
        let opts = parse_collation_options(options)?;
        rhoella::cldr_data::collation_compare_with(a, b, locale, &opts)
            .map(|order| match order {
                Ordering::Less => -1,
                Ordering::Equal => 0,
                Ordering::Greater => 1,
            })
            .map_err(|e| {
                PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(format!("{}", e))
            })
    })
}

/// Collation-based substring search: [start, end] code-point offsets or None.
#[pyfunction]
fn collation_search(
    py: Python<'_>,
    haystack: &str,
    needle: &str,
    locale: Option<&str>,
    options: Option<&str>,
) -> PyResult<Option<Vec<u32>>> {
    py.detach(|| {
        let opts = parse_collation_options(options)?;
        rhoella::cldr_data::collation_search(haystack, needle, locale, &opts)
            .map(|found| found.map(|(start, end)| vec![start as u32, end as u32]))
            .map_err(|e| {
                PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(format!("{}", e))
            })
    })
}

/// Point the core's CLDR loader at a sealed package directory.
#[pyfunction]
fn set_cldr_data_dir(py: Python<'_>, path: &str) {
    py.detach(|| {
        rhoella::cldr_data::set_data_dir(Some(std::path::PathBuf::from(path)));
    })
}

fn cldr_error(error: rhoella::FluentError) -> PyErr {
    PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(format!("{}", error))
}

fn json_option(value: Option<serde_json::Value>) -> Option<String> {
    value.map(|v| v.to_string())
}

#[pyfunction]
fn cldr_release(py: Python<'_>) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::release().map_err(cldr_error)
    })
}

#[pyfunction]
fn cldr_locales(py: Python<'_>) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::locales()
            .map(|locales| serde_json::Value::Array(
                locales.into_iter().map(serde_json::Value::String).collect(),
            ).to_string())
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn cldr_verify(py: Python<'_>) -> PyResult<bool> {
    py.detach(|| {
        rhoella::cldr_data::verify().map_err(cldr_error)
    })
}

#[pyfunction]
fn plural_rules(py: Python<'_>, locale: &str, plural_type: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::plural_rules(locale, plural_type)
            .map(|pairs| pairs.map(|pairs| {
                let mut map = serde_json::Map::new();
                for (key, value) in pairs {
                    map.insert(key, serde_json::Value::String(value));
                }
                serde_json::Value::Object(map).to_string()
            }))
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn plural_category(py: Python<'_>, number: &str, locale: &str, plural_type: &str) -> PyResult<String> {
    py.detach(|| {
        rhoella::plural_category(number, locale, plural_type).map_err(cldr_error)
    })
}

#[pyfunction]
fn plural_range(py: Python<'_>, start: &str, end: &str, locale: &str) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::plural_range(start, end, locale).map_err(cldr_error)
    })
}

#[pyfunction]
fn week_data(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::week_data(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn measurement_data(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::measurement_data(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn locale_display_pattern(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::locale_display_pattern(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn subdivision_names(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::subdivision_names(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn subdivision_name(py: Python<'_>, code: &str, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::subdivision_name(code, locale).map_err(cldr_error)
    })
}

#[pyfunction]
fn number_patterns(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::number_patterns(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn locale_layout(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::locale_layout(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn context_transforms(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::context_transforms(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn context_transform(py: Python<'_>, locale: &str, usage: &str, context: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::context_transform(locale, usage, context).map_err(cldr_error)
    })
}

#[pyfunction]
fn character_labels(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::character_labels(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn character_label(py: Python<'_>, locale: &str, key: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::character_label(locale, key).map_err(cldr_error)
    })
}

#[pyfunction]
fn character_label_pattern(py: Python<'_>, locale: &str, key: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::character_label_pattern(locale, key).map_err(cldr_error)
    })
}

#[pyfunction]
fn typographic_names(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::typographic_names(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn typographic_name(py: Python<'_>, locale: &str, code: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::typographic_name(locale, code).map_err(cldr_error)
    })
}

#[pyfunction]
fn exemplar_characters(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::exemplar_characters(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn compact_decimal_formats(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::compact_decimal_formats(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn compact_decimal_pattern(
    py: Python<'_>,
    locale: &str,
    magnitude: &str,
    count: &str,
    style: &str,
) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::compact_decimal_pattern(locale, magnitude, count, style)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn currency_spacing(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::currency_spacing(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn number_symbols_for(py: Python<'_>, locale: &str, numbering_system: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::number_symbols_for(locale, numbering_system)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn rg_scope(py: Python<'_>) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::rg_scope()
            .map(|value| value.to_string())
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn canonical_locale(py: Python<'_>, locale: &str) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::canonical_locale(locale).map_err(cldr_error)
    })
}

#[pyfunction]
fn numbering_system(py: Python<'_>, code: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::numbering_system(code)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn numbering_systems(py: Python<'_>) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::numbering_systems()
            .map(|value| value.to_string())
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn default_numbering_system(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::default_numbering_system(locale).map_err(cldr_error)
    })
}

#[pyfunction]
fn other_numbering_systems(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::other_numbering_systems(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn territory_containment(py: Python<'_>, code: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::territory_containment(code)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn territory_contains(py: Python<'_>, code: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::territory_contains(code)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn territory_containers(py: Python<'_>, code: &str) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::territory_containers(code)
            .map(|items| {
                serde_json::Value::Array(items.into_iter().map(serde_json::Value::String).collect())
                    .to_string()
            })
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn windows_zone(py: Python<'_>, windows_id: &str, territory: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::windows_zone(windows_id, territory)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn windows_zones(py: Python<'_>) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::windows_zones()
            .map(|value| value.to_string())
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn windows_zone_name(py: Python<'_>, iana_id: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::windows_zone_name(iana_id).map_err(cldr_error)
    })
}

#[pyfunction]
fn subdivision_contains(py: Python<'_>, code: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::subdivision_contains(code)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn subdivision_container(py: Python<'_>, code: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::subdivision_container(code).map_err(cldr_error)
    })
}

#[pyfunction]
fn subdivision_containment(py: Python<'_>) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::subdivision_containment()
            .map(|value| value.to_string())
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn character_fallback(py: Python<'_>, code: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::character_fallback(code)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn character_fallbacks(py: Python<'_>) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::character_fallbacks()
            .map(|value| value.to_string())
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn language_matching(py: Python<'_>) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::language_matching()
            .map(|value| value.to_string())
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn language_match_distance(py: Python<'_>, desired: &str, supported: &str) -> PyResult<i64> {
    py.detach(|| {
        rhoella::cldr_data::language_match_distance(desired, supported).map_err(cldr_error)
    })
}

#[pyfunction]
fn grammatical_data(py: Python<'_>) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::grammatical_data()
            .map(|value| value.to_string())
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn grammatical_features(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::grammatical_features(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn grammatical_derivations(py: Python<'_>, locale: &str) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::grammatical_derivations(locale)
            .map(|value| value.to_string())
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn person_list_gender(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::person_list_gender(locale).map_err(cldr_error)
    })
}

#[pyfunction]
fn emoji_annotation(py: Python<'_>, emoji: &str, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::emoji_annotation(emoji, locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn emoji_annotations(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::emoji_annotations(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}


#[pyfunction]
fn bcp47_keywords(py: Python<'_>) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::bcp47_keywords()
            .map(|value| value.to_string())
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn bcp47_keyword(py: Python<'_>, key: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::bcp47_keyword(key)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn subdivision_alias(py: Python<'_>, code: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::subdivision_alias(code)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn zone_alias(py: Python<'_>, zone_id: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::zone_alias(zone_id)
            .map(json_option)
            .map_err(cldr_error)
    })
}


#[pyfunction]
fn person_names(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::person_names(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn person_name_order(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::person_name_order(locale).map_err(cldr_error)
    })
}

#[pyfunction]
#[pyo3(signature = (locale="en-US", order=None, length=None, usage=None, formality=None))]
fn person_name_pattern(
    py: Python<'_>,
    locale: &str,
    order: Option<&str>,
    length: Option<&str>,
    usage: Option<&str>,
    formality: Option<&str>,
) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::person_name_pattern(locale, order, length, usage, formality)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn locale_keywords(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::locale_keywords(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn segmentations(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::segmentations(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn sentence_suppressions(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::sentence_suppressions(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn unit_gender(py: Python<'_>, unit: &str, locale: &str, form: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::unit_gender(unit, locale, form).map_err(cldr_error)
    })
}

#[pyfunction]
fn unit_grammatical_pattern(
    py: Python<'_>,
    unit: &str,
    count: &str,
    locale: &str,
    form: &str,
    grammatical_case: &str,
) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::unit_grammatical_pattern(unit, count, locale, form, grammatical_case)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn emoji_derived_annotation(py: Python<'_>, emoji: &str, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::emoji_derived_annotation(emoji, locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn emoji_derived_annotations(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::emoji_derived_annotations(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn currency_fraction(py: Python<'_>, code: &str) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::currency_fraction(code)
            .map(|value| value.to_string())
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn calendar_preference(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::calendar_preference(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn time_data(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::time_data(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn day_period_rules(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::day_period_rules(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn day_period(py: Python<'_>, time: &str, locale: &str, rule_type: &str) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::day_period(time, locale, rule_type).map_err(cldr_error)
    })
}

#[pyfunction]
fn unit_preferences(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::unit_preferences(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn unit_preference(py: Python<'_>, category: &str, locale: &str, usage: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::unit_preference(category, locale, usage)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn parent_locale(py: Python<'_>, locale: &str) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::parent_locale(locale).map_err(cldr_error)
    })
}

#[pyfunction]
fn collation_parent(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::collation_parent(locale).map_err(cldr_error)
    })
}

#[pyfunction]
fn maximize_locale(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::maximize_locale(locale).map_err(cldr_error)
    })
}

#[pyfunction]
fn minimize_locale(py: Python<'_>, locale: &str, favor: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::minimize_locale(locale, favor).map_err(cldr_error)
    })
}

#[pyfunction]
fn calendar_symbols(py: Python<'_>, locale: &str, calendar: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::calendar_symbols_in(locale, calendar)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn list_patterns(py: Python<'_>) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::list_patterns().map(|v| v.to_string()).map_err(cldr_error)
    })
}

#[pyfunction]
fn list(py: Python<'_>, items: &str, locale: &str, conj: &str, style: &str) -> PyResult<String> {
    py.detach(|| {
        let items: Vec<String> = serde_json::from_str(items)
            .map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(format!("ParseError: {e}")))?;
        let refs: Vec<&str> = items.iter().map(String::as_str).collect();
        rhoella::cldr_data::list(&refs, locale, conj, style).map_err(cldr_error)
    })
}

#[pyfunction]
fn number_symbols(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::number_symbols(locale).map(json_option).map_err(cldr_error)
    })
}

#[pyfunction]
fn number_format(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::number_format(locale).map(json_option).map_err(cldr_error)
    })
}

#[pyfunction]
fn rbnf(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::rbnf(locale).map(json_option).map_err(cldr_error)
    })
}

#[pyfunction]
fn display_name(py: Python<'_>, code: &str, locale: &str, kind: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::display_name(code, locale, kind).map_err(cldr_error)
    })
}

#[pyfunction]
fn code_pattern(py: Python<'_>, kind: &str, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::code_pattern(kind, locale).map_err(cldr_error)
    })
}

#[pyfunction]
fn unit_name(py: Python<'_>, unit: &str, locale: &str, form: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::unit_name(unit, locale, form).map_err(cldr_error)
    })
}

#[pyfunction]
fn unit_pattern(py: Python<'_>, unit: &str, count: &str, locale: &str, form: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::unit_pattern(unit, count, locale, form).map_err(cldr_error)
    })
}

#[pyfunction]
fn unit_compound_pattern(
    py: Python<'_>,
    compound: &str,
    count: Option<&str>,
    locale: &str,
    form: &str,
) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::unit_compound_pattern(compound, count, locale, form).map_err(cldr_error)
    })
}

#[pyfunction]
fn unit_sequence(py: Python<'_>, items: &str, locale: &str, form: &str) -> PyResult<String> {
    py.detach(|| {
        let items: Vec<String> = serde_json::from_str(items)
            .map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(format!("ParseError: {e}")))?;
        let refs: Vec<&str> = items.iter().map(String::as_str).collect();
        rhoella::cldr_data::unit_sequence(&refs, locale, form).map_err(cldr_error)
    })
}

#[pyfunction]
fn duration_pattern(py: Python<'_>, kind: &str, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::duration_pattern(kind, locale).map_err(cldr_error)
    })
}

#[pyfunction]
fn coordinate_unit_name(py: Python<'_>, locale: &str, form: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::coordinate_unit_name(locale, form).map_err(cldr_error)
    })
}

#[pyfunction]
fn coordinate_unit_pattern(
    py: Python<'_>,
    direction: &str,
    locale: &str,
    form: &str,
) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::coordinate_unit_pattern(direction, locale, form).map_err(cldr_error)
    })
}

#[pyfunction]
fn spellout_decimal(py: Python<'_>, number: &str, locale: &str, ruleset: &str) -> PyResult<String> {
    py.detach(|| {
        rhoella::spellout_decimal(number, locale, ruleset).map_err(cldr_error)
    })
}

#[pyfunction]
fn ordinal_decimal(py: Python<'_>, number: &str, locale: &str, ruleset: &str) -> PyResult<String> {
    py.detach(|| {
        rhoella::ordinal_decimal(number, locale, ruleset).map_err(cldr_error)
    })
}

#[pyfunction]
fn currency_name(py: Python<'_>, code: &str, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::currency_name(code, locale).map_err(cldr_error)
    })
}

#[pyfunction]
fn currency_symbol(py: Python<'_>, code: &str, locale: &str, form: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::currency_symbol(code, locale, form).map_err(cldr_error)
    })
}

#[pyfunction]
fn currency_pattern(py: Python<'_>, code: &str, count: &str, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::currency_pattern(code, count, locale).map_err(cldr_error)
    })
}

#[pyfunction]
fn date_field_name(py: Python<'_>, field: &str, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::date_field_name(field, locale).map_err(cldr_error)
    })
}

#[pyfunction]
fn relative_date(py: Python<'_>, field: &str, offset: i32, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::relative_date(field, offset, locale).map_err(cldr_error)
    })
}

#[pyfunction]
fn relative_time_pattern(
    py: Python<'_>,
    field: &str,
    count: &str,
    locale: &str,
    direction: &str,
) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::relative_time_pattern(field, count, locale, direction).map_err(cldr_error)
    })
}

#[pyfunction]
fn date_pattern(py: Python<'_>, locale: &str, kind: &str, format: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::date_pattern(locale, kind, format).map_err(cldr_error)
    })
}

#[pyfunction]
fn date_skeleton(py: Python<'_>, locale: &str, skeleton: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::date_skeleton(locale, skeleton).map_err(cldr_error)
    })
}

#[pyfunction]
fn rbnf_rulesets(py: Python<'_>, locale: &str) -> PyResult<String> {
    py.detach(|| {
        rhoella::cldr_data::rbnf_rulesets(locale)
            .map(|value| value.to_string())
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn date_interval_patterns(
    py: Python<'_>,
    locale: &str,
    skeleton: &str,
) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::date_interval_patterns(locale, skeleton)
            .map(|value| value.map(|v| v.to_string()))
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn date_interval_pattern(
    py: Python<'_>,
    locale: &str,
    skeleton: &str,
    greatest_difference: &str,
) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::date_interval_pattern(locale, skeleton, greatest_difference)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn interval_format_fallback(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::interval_format_fallback(locale).map_err(cldr_error)
    })
}

#[pyfunction]
fn time_zone_name(
    py: Python<'_>,
    zone: &str,
    locale: &str,
    width: &str,
    kind: &str,
) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::time_zone_name(zone, locale, width, kind).map_err(cldr_error)
    })
}

#[pyfunction]
fn time_zone_exemplar_city(py: Python<'_>, zone: &str, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::time_zone_exemplar_city(zone, locale).map_err(cldr_error)
    })
}

#[pyfunction]
fn metazone_name(
    py: Python<'_>,
    metazone: &str,
    locale: &str,
    width: &str,
    kind: &str,
) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::metazone_name(metazone, locale, width, kind).map_err(cldr_error)
    })
}

#[pyfunction]
fn time_zone_formats(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::time_zone_formats(locale)
            .map(|value| value.map(|v| v.to_string()))
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn time_zone_metazone(py: Python<'_>, zone: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::time_zone_metazone(zone).map_err(cldr_error)
    })
}

#[pyfunction]
fn delimiters(py: Python<'_>, locale: &str) -> PyResult<Option<String>> {
    py.detach(|| {
        rhoella::cldr_data::delimiters(locale)
            .map(json_option)
            .map_err(cldr_error)
    })
}

#[pyfunction]
fn spellout(py: Python<'_>, number: i64, locale: &str, ruleset: &str) -> PyResult<String> {
    py.detach(|| {
        rhoella::spellout(number as i128, locale, ruleset).map_err(cldr_error)
    })
}

#[pyfunction]
fn ordinal(py: Python<'_>, number: i64, locale: &str, ruleset: &str) -> PyResult<String> {
    py.detach(|| {
        rhoella::ordinal(number as i128, locale, ruleset).map_err(cldr_error)
    })
}

// Free-threaded CPython (rhoella/rhoella-py#106): the module declares
// Py_MOD_GIL_NOT_USED (gil_used = false) — importing it on a 3.13t+
// free-threaded interpreter keeps the GIL disabled. Every pure-Rust
// call runs under py.detach, the CLDR state is behind its own Mutex,
// and the unsendable NativeBundle stays thread-confined (PyO3 enforces
// the owning thread at runtime).
#[pymodule(gil_used = false)]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(collation_sort_key, m)?)?;
    m.add_function(wrap_pyfunction!(collation_compare, m)?)?;
    m.add_function(wrap_pyfunction!(collation_sort_key_with, m)?)?;
    m.add_function(wrap_pyfunction!(collation_compare_with, m)?)?;
    m.add_function(wrap_pyfunction!(collation_search, m)?)?;
    m.add_function(wrap_pyfunction!(set_cldr_data_dir, m)?)?;
    m.add_function(wrap_pyfunction!(cldr_release, m)?)?;
    m.add_function(wrap_pyfunction!(cldr_locales, m)?)?;
    m.add_function(wrap_pyfunction!(cldr_verify, m)?)?;
    m.add_function(wrap_pyfunction!(plural_rules, m)?)?;
    m.add_function(wrap_pyfunction!(plural_category, m)?)?;
    m.add_function(wrap_pyfunction!(plural_range, m)?)?;
    m.add_function(wrap_pyfunction!(week_data, m)?)?;
    m.add_function(wrap_pyfunction!(measurement_data, m)?)?;
    m.add_function(wrap_pyfunction!(locale_display_pattern, m)?)?;
    m.add_function(wrap_pyfunction!(subdivision_names, m)?)?;
    m.add_function(wrap_pyfunction!(subdivision_name, m)?)?;
    m.add_function(wrap_pyfunction!(number_patterns, m)?)?;
    m.add_function(wrap_pyfunction!(locale_layout, m)?)?;
    m.add_function(wrap_pyfunction!(context_transforms, m)?)?;
    m.add_function(wrap_pyfunction!(context_transform, m)?)?;
    m.add_function(wrap_pyfunction!(character_labels, m)?)?;
    m.add_function(wrap_pyfunction!(character_label, m)?)?;
    m.add_function(wrap_pyfunction!(character_label_pattern, m)?)?;
    m.add_function(wrap_pyfunction!(typographic_names, m)?)?;
    m.add_function(wrap_pyfunction!(typographic_name, m)?)?;
    m.add_function(wrap_pyfunction!(exemplar_characters, m)?)?;
    m.add_function(wrap_pyfunction!(compact_decimal_formats, m)?)?;
    m.add_function(wrap_pyfunction!(compact_decimal_pattern, m)?)?;
    m.add_function(wrap_pyfunction!(currency_spacing, m)?)?;
    m.add_function(wrap_pyfunction!(number_symbols_for, m)?)?;
    m.add_function(wrap_pyfunction!(rg_scope, m)?)?;
    m.add_function(wrap_pyfunction!(canonical_locale, m)?)?;
    m.add_function(wrap_pyfunction!(numbering_system, m)?)?;
    m.add_function(wrap_pyfunction!(numbering_systems, m)?)?;
    m.add_function(wrap_pyfunction!(default_numbering_system, m)?)?;
    m.add_function(wrap_pyfunction!(other_numbering_systems, m)?)?;
    m.add_function(wrap_pyfunction!(territory_containment, m)?)?;
    m.add_function(wrap_pyfunction!(territory_contains, m)?)?;
    m.add_function(wrap_pyfunction!(territory_containers, m)?)?;
    m.add_function(wrap_pyfunction!(windows_zone, m)?)?;
    m.add_function(wrap_pyfunction!(windows_zones, m)?)?;
    m.add_function(wrap_pyfunction!(windows_zone_name, m)?)?;
    m.add_function(wrap_pyfunction!(subdivision_contains, m)?)?;
    m.add_function(wrap_pyfunction!(subdivision_container, m)?)?;
    m.add_function(wrap_pyfunction!(subdivision_containment, m)?)?;
    m.add_function(wrap_pyfunction!(character_fallback, m)?)?;
    m.add_function(wrap_pyfunction!(character_fallbacks, m)?)?;
    m.add_function(wrap_pyfunction!(language_matching, m)?)?;
    m.add_function(wrap_pyfunction!(language_match_distance, m)?)?;
    m.add_function(wrap_pyfunction!(grammatical_data, m)?)?;
    m.add_function(wrap_pyfunction!(grammatical_features, m)?)?;
    m.add_function(wrap_pyfunction!(grammatical_derivations, m)?)?;
    m.add_function(wrap_pyfunction!(person_list_gender, m)?)?;
    m.add_function(wrap_pyfunction!(emoji_annotation, m)?)?;
    m.add_function(wrap_pyfunction!(emoji_annotations, m)?)?;
    m.add_function(wrap_pyfunction!(bcp47_keywords, m)?)?;
    m.add_function(wrap_pyfunction!(bcp47_keyword, m)?)?;
    m.add_function(wrap_pyfunction!(subdivision_alias, m)?)?;
    m.add_function(wrap_pyfunction!(zone_alias, m)?)?;
    m.add_function(wrap_pyfunction!(person_names, m)?)?;
    m.add_function(wrap_pyfunction!(person_name_order, m)?)?;
    m.add_function(wrap_pyfunction!(person_name_pattern, m)?)?;
    m.add_function(wrap_pyfunction!(locale_keywords, m)?)?;
    m.add_function(wrap_pyfunction!(segmentations, m)?)?;
    m.add_function(wrap_pyfunction!(sentence_suppressions, m)?)?;
    m.add_function(wrap_pyfunction!(unit_gender, m)?)?;
    m.add_function(wrap_pyfunction!(unit_grammatical_pattern, m)?)?;
    m.add_function(wrap_pyfunction!(emoji_derived_annotation, m)?)?;
    m.add_function(wrap_pyfunction!(emoji_derived_annotations, m)?)?;
    m.add_function(wrap_pyfunction!(currency_fraction, m)?)?;
    m.add_function(wrap_pyfunction!(calendar_preference, m)?)?;
    m.add_function(wrap_pyfunction!(time_data, m)?)?;
    m.add_function(wrap_pyfunction!(day_period_rules, m)?)?;
    m.add_function(wrap_pyfunction!(day_period, m)?)?;
    m.add_function(wrap_pyfunction!(unit_preferences, m)?)?;
    m.add_function(wrap_pyfunction!(unit_preference, m)?)?;
    m.add_function(wrap_pyfunction!(parent_locale, m)?)?;
    m.add_function(wrap_pyfunction!(collation_parent, m)?)?;
    m.add_function(wrap_pyfunction!(maximize_locale, m)?)?;
    m.add_function(wrap_pyfunction!(minimize_locale, m)?)?;
    m.add_function(wrap_pyfunction!(calendar_symbols, m)?)?;
    m.add_function(wrap_pyfunction!(list_patterns, m)?)?;
    m.add_function(wrap_pyfunction!(list, m)?)?;
    m.add_function(wrap_pyfunction!(number_symbols, m)?)?;
    m.add_function(wrap_pyfunction!(number_format, m)?)?;
    m.add_function(wrap_pyfunction!(rbnf, m)?)?;
    m.add_function(wrap_pyfunction!(display_name, m)?)?;
    m.add_function(wrap_pyfunction!(code_pattern, m)?)?;
    m.add_function(wrap_pyfunction!(unit_name, m)?)?;
    m.add_function(wrap_pyfunction!(unit_pattern, m)?)?;
    m.add_function(wrap_pyfunction!(unit_compound_pattern, m)?)?;
    m.add_function(wrap_pyfunction!(unit_sequence, m)?)?;
    m.add_function(wrap_pyfunction!(duration_pattern, m)?)?;
    m.add_function(wrap_pyfunction!(coordinate_unit_name, m)?)?;
    m.add_function(wrap_pyfunction!(coordinate_unit_pattern, m)?)?;
    m.add_function(wrap_pyfunction!(rbnf_rulesets, m)?)?;
    m.add_function(wrap_pyfunction!(date_pattern, m)?)?;
    m.add_function(wrap_pyfunction!(date_field_name, m)?)?;
    m.add_function(wrap_pyfunction!(relative_date, m)?)?;
    m.add_function(wrap_pyfunction!(relative_time_pattern, m)?)?;
    m.add_function(wrap_pyfunction!(time_zone_name, m)?)?;
    m.add_function(wrap_pyfunction!(time_zone_exemplar_city, m)?)?;
    m.add_function(wrap_pyfunction!(metazone_name, m)?)?;
    m.add_function(wrap_pyfunction!(time_zone_formats, m)?)?;
    m.add_function(wrap_pyfunction!(time_zone_metazone, m)?)?;
    m.add_function(wrap_pyfunction!(date_skeleton, m)?)?;
    m.add_function(wrap_pyfunction!(currency_name, m)?)?;
    m.add_function(wrap_pyfunction!(currency_symbol, m)?)?;
    m.add_function(wrap_pyfunction!(currency_pattern, m)?)?;
    m.add_function(wrap_pyfunction!(delimiters, m)?)?;
    m.add_function(wrap_pyfunction!(spellout_decimal, m)?)?;
    m.add_function(wrap_pyfunction!(ordinal_decimal, m)?)?;
    m.add_function(wrap_pyfunction!(spellout, m)?)?;
    m.add_function(wrap_pyfunction!(ordinal, m)?)?;
    m.add_function(wrap_pyfunction!(format_with_locale, m)?)?;
    m.add_function(wrap_pyfunction!(format_with_options, m)?)?;
    m.add_class::<NativeBundle>()?;
    Ok(())
}

fn parse_messages(messages_json: &str) -> PyResult<std::collections::HashMap<String, rhoella::Message>> {
    let raw: std::collections::HashMap<String, String> = serde_json::from_str(messages_json)
        .map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(format!("ParseError: {e}")))?;
    let mut resource = String::new();
    for (id, value) in &raw {
        resource.push_str(id);
        resource.push_str(" = ");
        let indented = value
            .lines()
            .enumerate()
            .map(|(index, line)| if index == 0 { line.to_string() } else { format!("    {line}") })
            .collect::<Vec<_>>()
            .join("\n");
        resource.push_str(&indented);
        resource.push('\n');
    }
    let parsed = rhoella::parse(&resource).map_err(cldr_error)?;
    Ok(parsed.into_iter().map(|message| (message.id.clone(), message)).collect())
}

/// Raw-pattern Fluent formatting with the host locale (rhoella 0.3.1).
#[pyfunction]
fn format_with_locale(
    py: Python<'_>,
    pattern: &str,
    vars_json: &str,
    messages_json: &str,
    locale: &str,
) -> PyResult<String> {
    py.detach(|| {
        let vars: std::collections::HashMap<String, String> = serde_json::from_str(vars_json)
            .map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(format!("ParseError: {e}")))?;
        let messages = parse_messages(messages_json)?;
        rhoella::format_with_locale(pattern, &vars, &messages, locale).map_err(cldr_error)
    })
}

/// Raw-pattern Fluent formatting with the host locale and isolation.
#[pyfunction]
fn format_with_options(
    py: Python<'_>,
    pattern: &str,
    vars_json: &str,
    messages_json: &str,
    locale: &str,
    use_isolating: bool,
) -> PyResult<String> {
    py.detach(|| {
        let vars: std::collections::HashMap<String, String> = serde_json::from_str(vars_json)
            .map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(format!("ParseError: {e}")))?;
        let messages = parse_messages(messages_json)?;
        rhoella::format_with_options(pattern, &vars, &messages, locale, use_isolating)
            .map_err(cldr_error)
    })
}

/// A stateful Fluent bundle over the Rust core (default registry).
#[pyclass(unsendable)]
struct NativeBundle {
    inner: rhoella::Bundle,
}

#[pymethods]
impl NativeBundle {
    #[new]
    fn new() -> Self {
        Self {
            inner: rhoella::Bundle::new(),
        }
    }

    fn add_resource(&mut self, source: &str) -> PyResult<()> {
        self.inner
            .add_resource(source)
            .map(|_| ())
            .map_err(cldr_error)
    }

    #[pyo3(signature = (id, vars_json=None, attribute=None))]
    fn format(
        &self,
        id: &str,
        vars_json: Option<&str>,
        attribute: Option<&str>,
    ) -> PyResult<Option<String>> {
        let vars: std::collections::HashMap<String, String> = match vars_json {
            Some(json) => serde_json::from_str(json)
                .map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(format!("ParseError: {e}")))?,
            None => std::collections::HashMap::new(),
        };
        self.inner
            .format(id, &vars, attribute)
            .map_err(cldr_error)
    }

    fn set_locale(&mut self, locale: &str) {
        self.inner.set_locale(locale);
    }
}

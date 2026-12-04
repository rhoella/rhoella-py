//! The rhoella Rust core, bound for Python (PyO3) — rhoella#31/#32.
//! One engine implementation; byte-identity by construction.

use pyo3::prelude::*;

/// The UCA sort key bytes for one string under the locale's collation
/// (root when `locale` is None) — the sealed tailoring resolved through
/// the subtag ladder (rhoella#38).
#[pyfunction]
fn collation_sort_key(input: &str, locale: Option<&str>) -> PyResult<Vec<u8>> {
    rhoella::cldr_data::collation_sort_key(input, locale).map_err(|e| {
        PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(format!("{}: {}", e.kind(), e))
    })
}

/// Byte-level collation of two strings: -1 / 0 / 1 under the locale's
/// collation (root when `locale` is None).
#[pyfunction]
fn collation_compare(a: &str, b: &str, locale: Option<&str>) -> PyResult<i8> {
    use std::cmp::Ordering;
    rhoella::cldr_data::collation_compare(a, b, locale)
        .map(|order| match order {
            Ordering::Less => -1,
            Ordering::Equal => 0,
            Ordering::Greater => 1,
        })
        .map_err(|e| {
            PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(format!("{}: {}", e.kind(), e))
        })
}

/// Point the core's CLDR loader at a sealed package directory.
#[pyfunction]
fn set_cldr_data_dir(path: &str) {
    rhoella::cldr_data::set_data_dir(Some(std::path::PathBuf::from(path)));
}

#[pymodule]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(collation_sort_key, m)?)?;
    m.add_function(wrap_pyfunction!(collation_compare, m)?)?;
    m.add_function(wrap_pyfunction!(set_cldr_data_dir, m)?)?;
    Ok(())
}

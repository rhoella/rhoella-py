//! The rhoella Rust core, bound for Python (PyO3) — rhoella#31/#32.
//! One engine implementation; byte-identity by construction.

use pyo3::prelude::*;

/// Render a number under a profile: the number profile interpreter
/// (docs/number-profiles/SPEC.md) in the Rust core.
#[pyfunction]
#[pyo3(signature = (value, profile = "base", format = None, lang = "en"))]
fn render_number(
    value: &str,
    profile: &str,
    format: Option<&str>,
    lang: &str,
) -> PyResult<String> {
    rhoella::render_number(value, profile, format, lang)
        .map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(format!("{}: {}", e.kind(), e)))
}

/// Point the core's profile loader at a profile directory.
#[pyfunction]
fn set_profiles_data_dir(path: &str) {
    rhoella::set_profiles_data_dir(std::path::Path::new(path));
}

#[pymodule]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(render_number, m)?)?;
    m.add_function(wrap_pyfunction!(set_profiles_data_dir, m)?)?;
    Ok(())
}

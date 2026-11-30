# rhoella-py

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

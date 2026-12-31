# Security policy

## Supported versions

The latest released version on PyPI (the `0.3.x` line) receives security
fixes. Older versions are not maintained; please upgrade before reporting
an issue.

## Reporting a vulnerability

Please report vulnerabilities **privately** through GitHub's private
vulnerability reporting:

1. Open <https://github.com/rhoella/rhoella-py/security/advisories/new>
   (or the repository's **Security** tab → **Report a vulnerability**).
2. Describe the issue: affected version(s), the affected surface (the
   pure-Python engine, the PyO3 extension `rhoella._native`, the CLDR
   package loader, or the CLI tools), a minimal reproduction, and the
   impact you believe it has.

Do **not** open a public issue, discussion, or pull request for a
suspected vulnerability. We will acknowledge the report through the
advisory, coordinate a fix and a release, and credit the reporter in the
published advisory unless they prefer otherwise.

## Scope

In scope: memory-safety or panic bugs in the PyO3 extension, crashes or
denial of service caused by crafted FTL / MessageFormat 2 input, CLDR
package seal verification bypasses (a tampered artifact that is accepted
as verified), and supply-chain issues in this repository's release
workflows.

Out of scope: vulnerabilities in dependencies that are already fixed
upstream (report those to the upstream project), and the behaviour of
data packages installed from untrusted sources outside the sealed
package verification.

## Trust signals

- Release artifacts are built in GitHub Actions with build provenance:
  `gh attestation verify <file> --repo rhoella/rhoella-py`.
- PyPI uploads use Trusted Publishing (OIDC), with no long-lived tokens.
- The repository is scored by the OpenSSF Scorecard (see the badge on the
  README).

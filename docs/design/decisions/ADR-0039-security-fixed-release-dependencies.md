---
id: ADR-0039
title: Security-fixed engine and portable reviewed release tools
type: adr
status: accepted
decision-makers: [contact@btk-consulting.fr]
owner: contact@btk-consulting.fr
created: 2026-11-30
updated: 2026-11-30
parents: [REQ-0030, REQ-0048]
depends_on: [ADR-0034, ADR-0035, SPEC-0052, TC-0056]
tags: [security, dependency-approval, distribution]
---

# ADR-0039: Security-fixed release dependencies

## Context

The operator requested publishable packages, review of remaining dependencies
and their release notes, and GitHub-hosted release builds. The dependency audit
matched the selected engine sources and build-tool versions to published
advisories. This implementation decision selects a coordinated remediation
within that release-preparation scope; it is not a claim that the operator
individually reviewed these exact new archive hashes or that native tests passed.

## Decision

Supersede only the active dependency versions in ADR-0034/ADR-0035 with reviewed
release inputs: rusqlite 0.43.0, libsqlite3-sys 0.40.0, sqlcipher-src 420.0.0
(SQLCipher 4.20.0 / SQLite 3.54.1), sqlite-wasm-rs 0.6.3, Kotlin build plugin and
standalone compiler 2.4.21, and upgrade-only Guava constraint 33.8.0-jre.
Use the published rusqlite crate instead of the earlier development Git pin.
Keep default features disabled and existing platform/provider selections.

Keep SQLCipher compatibility 4, supplied 32-byte raw keys, the full existing
cipher profile and fail-closed opens. No conversion, key rotation, fallback,
new runtime dependency or public API change is part of this decision. The
standalone Kotlin SDK's runtime/language compatibility remains 2.1; upgrading
its build compiler does not silently upgrade its published runtime dependency.

Portable tool locations are configuration, never authority to run unreviewed
bytes. Verify exact upstream archive identities, complete compiler closures and
runtime hashes before activation. Preserve isolated Gradle homes, disabled
shared/remote build caches and every existing source, license/provider, export,
packaging and runtime gate. Fresh provider inspection must justify new evidence.
No old evidence may be rebound merely by replacing its hashes.

## Primary review inputs

- [rusqlite 0.43.0](https://github.com/rusqlite/rusqlite/releases/tag/v0.43.0):
  review its empty-SQL rejection and optional API safety fixes against actual
  HoyaDB usage; the upstream manifests coordinate the new native/WASM engines.
- [SQLCipher 4.20.0](https://github.com/sqlcipher/sqlcipher/releases/tag/v4.20.0)
  and [the sqlcipher-src advisory](https://rustsec.org/advisories/RUSTSEC-2026-0502.html).
- [sqlite-wasm-rs comparison](https://github.com/Spxg/sqlite-wasm-rs/compare/0.6.2...0.6.3).
- [Kotlin 2.4.21](https://github.com/JetBrains/kotlin/releases/tag/v2.4.21)
  and [the build-cache advisory](https://github.com/advisories/GHSA-r937-wjx7-w2jp).
- [Guava 33.8.0](https://github.com/google/guava/releases/tag/v33.8.0)
  and [the deserialization advisory](https://github.com/google/guava/security/advisories/GHSA-xxph-c9ww-hj94).

## Consequences and acceptance

TC-0056 requires actual engine-version checks, opening a synthetic database
created by SQLCipher 4.19.0 with its original key, wrong-key nonmutation,
native/WASM functional regressions, freshly reviewed licenses/providers and
installed consumers. The older accepted ADR text remains historical evidence.
This decision authorizes implementation and review; it does not certify
platform support, credential validity or publication readiness.

## 2026-11-30 build-runtime patch selection

The hosted recipes also select Node22.23.5, Python3.14.10 and npm11.21.3
within their existing major lines. [Node's security release](https://nodejs.org/en/blog/release/v22.23.5)
fixes HTTP/2 and TLS issues; [Python's security release](https://www.python.org/downloads/release/python-31410/)
blocks compromised CA keys and fixes tarfile link handling.
[npm11.21.3](https://github.com/npm/cli/releases/tag/v11.21.3) contains CLI
maintenance fixes, including Git Bash handling and install-script checks.
These are build/publishing tools, not new package runtime dependencies.

This selects target inputs; actual hosted runs must still verify them. In
particular, the RN official included-build Kotlin graph and its additional
plugin closure remain separate review/activation gates. A root version edit
or a disabled cache does not certify that full graph or native app conformance.

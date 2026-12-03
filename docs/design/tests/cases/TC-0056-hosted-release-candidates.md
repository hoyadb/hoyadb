---
id: TC-0056
title: Hosted candidates retain provenance and publish exact checked artifacts
type: test-case
status: draft
owner: contact@btk-consulting.fr
created: 2026-11-30
updated: 2026-12-03
parents: [TP-0001]
verifies: [SPEC-0052]
tags: [distribution, regression, security]
---

# TC-0056: Hosted release candidates

1. Relocate a synthetic reviewed Android compiler/runtime closure and select it
   through explicit environment roots. Build the fixture without consulting an
   installed developer toolchain. Changed bytes and Java injection still fail
   before compiler activation; no regression test activates synthetic binaries.
2. Generate a remote Swift package from a task-owned XCFramework ZIP. Reject
   malformed versions, unexpected archive contents, wrong checksums, changed
   source inventories and untrusted or unsuccessful candidate workflow runs.
3. Inspect freshly built Apple provider imports and Android ELF slices. Reject
   stale evidence, unapproved providers, missing exports and insufficient page
   alignment while retaining every existing notice and source-identity check.
4. Run protected storage and installed-consumer compatibility checks against the
   security-fixed engine; old format-4 fixtures open with the original key and
   wrong keys or malformed database/WAL inputs never mutate the original files.
5. Run the final workflows on GitHub-hosted machines. Verify registry credentials
   and a disposable signature without releasing artifacts; publication remains
   a separately reviewed operation on the exact candidate.
   Credential verification is independently dispatchable on main before any
   tag or candidate artifact exists, retains both protected environments, and
   contains no publishing command.
6. Execute complete Pages verification, including native language examples and
   browser checks. Do not infer platform execution from a source-only check.
7. Execute `docs/public/check_kotlin_compiler.py` with the reviewed compiler and
   runtime inputs. Language/API 2.1 code must compile with strict warnings and
   emit Java 8 bytecode; a source deprecation must still fail. Only the expected
   version diagnostics for this retained compatibility profile are suppressed.
8. Select Intel macOS 26/Xcode 26.5 (17F42) and LLVM 20.1.8 for hosted builds.
   Run the unchanged two-package-manager Swift import that failed on Xcode
   26.3, the complete native checks and the actual WASM build (DEF-0076).
   No compiler flag, duplicate-map check or provider gate is weakened.
9. Boot diagnostics retain numeric effective CPU/RAM/heap settings and service
   start/exit counts from a bounded complete-line sample. Missing/invalid
   settings stay unknown; completion outside the sample is not inferred.
   The manual observation defaults off and runs only after failure. Success
   and failure both clean up only the launched process and leave existing
   guide evidence unchanged. Existing devices reject before launch or stop.
   A measured late boot never changes the failed job or admits Pages.
   A separate startup sample retains a middle-of-log failure while excluding
   authentication fields, a long field crossing the input boundary and bytes
   beyond the first MiB. UTF-8 expansion still respects the one-MiB output cap
   and complete-line boundary. CI names only the two sanitized artifacts.

10. The candidate's Android SDK job consumes only its same-run native artifact
    at the exact source commit. Wrong run/repository/tag/source identity and
    changed sources or artifact bytes reject before activation. A build or
    incomplete runtime receipt cannot pass. Wrong actual ABI/API/page size rejects
    before the SDK run and still stops only the launched VM; an occupied serial
    is never reused or stopped. The unchanged promotion gate requires the whole
    candidate workflow to succeed. Evidence excludes raw emulator logs and
    signing material; no mobile/RN conformance is inferred from fixture tests.
    On a fresh checkout without guide outputs, emulator startup creates its
    log parent after AVD validation and before launch. The regression reproduces
    the missing-parent failure, preserves prior guide evidence, and requires
    the original boot/cleanup checks; no real process is launched by this fixture.

11. The separate hosted RN tool observation reads the fixed Ruby archive and
    named provider/tool metadata without extracting archives or activating tools.
    Malformed Mach-O bounds, overlapping slices, duplicated/missing x86_64
    selection and unexpected non-system provider imports fail closed. Replacing
    a provider pathname after opening it
    must reject instead of associating old bytes with the replacement's identity.
    Compare canonical imports only against the resolved targets of the four fixed
    provider aliases; never resolve an unrecognized import. Keep unknown import
    counts and hashes without sharing their raw names. Hash the fixed OS/Xcode
    helper list without execution, reject unlisted alias targets, and observe
    simulator wrapper/version agreement without running first-launch setup.
    Upload only the named sanitized JSON: hashes, counts, fixed provider labels
    and validated public source/version/license fields. Credentials, private or
    malformed URLs, raw local paths and complete receipts/formulas remain local.
    Missing or unknown evidence cannot grant activation or RN runtime acceptance.
    Keep the observation harness revision separate from the candidate revision.

12. Xcode system-component preparation defaults off and rejects local, push,
    wrong-platform or wrong-tool contexts before activation. Only explicit
    manual selection on the fresh hosted review branch may run the fixed
    Xcode 26.5 first-launch command. Its isolated privileged supervisor owns
    the measured installer session, bounds execution and cleanup, and retains
    timeouts, interruptions, permission failures and incomplete cleanup as
    failures. Wrong worker/source identities or changed providers reject.
    Post-setup metadata must match the selected wrapper. Share only the named
    sanitized receipt; raw command context and output stay local. Neither setup
    nor its mocked controls establish ordinary consumer or runtime acceptance.

    **2026-12-03 user-authorized supersession of the version-match clause:**
    The retained first-launch failures and wrapper `1051.54` / installed
    `1051.55` observations remain historical failures under the earlier rule.
    The user explicitly authorized a compatibility test for this exact pair,
    bound to the reviewed wrapper, component metadata and direct simctl /
    xcodebuild byte identities. Record a distinct
    `compatibility-test-authorized` disposition and retain
    `installed_version_matches_wrapper=false`; do not describe the versions
    as matching or accept an arbitrary newer component. Missing authorization,
    any changed identity or another pair rejects. A fresh selected first-launch
    worker, successful owned cleanup, unchanged source/provider/tool observations
    and the independently pinned expected record remain required. This permits
    the compatibility test only: the 51 runtime groups, process restart, packed
    identities and owned simulator cleanup remain unchanged. The runtime profile
    still denies an implicit wrapper-triggered xcodebuild setup.

13. Ordinary RN iOS candidate acceptance is a separate manual, default-off job
    on the review branch. Keep the harness revision separate from the exact
    candidate checkout. Require explicit setup and the independently pinned
    expected tool record before any candidate payload execution; current-job
    observations cannot enroll new expected identities. Download only the two
    fixed artifact IDs as raw ZIPs, verify their full identities and file tables,
    and retain the complete source/proof/graph/runtime gates in the caller.
    The API credential is confined to metadata acquisition and the fixed-ID
    download actions. Upload only the explicit sanitized acceptance receipt;
    no raw log/report/map/environment directory is shared. An earlier setup or
    preparation failure remains a failed job with an incomplete receipt.
    A receiver close failure must also retain an incomplete outcome even when
    all three reports validated; raw close-error detail remains local.
    Network failures retain only a fixed recipe stage and numeric HTTP status;
    exception text, URLs, response headers and response bodies remain local.
    Before upload, the always-retainer prints only an allowlisted scalar
    stage/status summary and up to three fixed container-phase records, so
    artifact-service failure cannot erase known failure facts. Malformed or
    missing facts remain unknown/incomplete; raw receipt/graph/argv/environment
    content and arbitrary error-type text never enter this console fallback.
    Container facts retain only bounded PID/exit, fixed name/index and strict
    cleanup/source/environment booleans (null when unobserved), without changing
    command identities, budgets, cleanup or acceptance gates.
    A failed Xcode phase must retain sanitized stdout/stderr facts before its
    gate rejects: stable full-file size/hash, at most one MiB scanned per stream,
    explicit truncation, fixed family/component matches and at most four numeric
    Cocoa/POSIX codes per domain. Matches are observations, not a root-cause
    conclusion; an unknown cause stays unknown. Re-sanitize these records for
    both the public receipt and scalar console fallback. Reject malformed
    identities/types/ranges and keep changed/unreadable logs unknown. Controls
    containing private messages/paths/URLs and unexpected fields must share none
    of that text. Preserve all original execution and acceptance checks.

14. The separate short Xcode diagnostic is manual and defaults off. The
    registered observation workflow may route an explicit diagnostic selection
    to the local reusable workflow at the same commit. Preserve the manual,
    repository and review-branch guards, typed false defaults and ordinary
    acceptance job; skip duplicate observation only for the new selection.
    Require the unchanged fresh selected setup, exact reviewed identities and
    authorized compatibility pair. Build only the tracked first-party app and local Swift
    package, with no external package or native-container acquisition, no Pod,
    Ruby or npm operation and no simulator launch. Keep HOME unchanged, the
    ordinary cache boundary and write/network profile, two workers, a fixed
    300-second build and the existing owned supervisor/finite cleanup. Missing
    outputs, timeout, nonzero exit, incomplete cleanup or input drift remain
    incomplete. Do not change permission roots to make this diagnostic pass.
    Re-sanitize its public receipt and fixed scalar console rows: only bounded
    execution facts and stream identities/labels/codes, plus strict booleans for
    absolute SwiftPM user configuration/security/cache/repository path categories
    bound to public primary path declarations. Reject path lookalikes, other
    homes, URLs, malformed fields and private text. Unreadable/changed logs stay
    unknown; matches are observations, not a cause or proof of reproduction.
    Retain fixed process-launch and manifest compilation/evaluation signatures
    and exact helper path/basename tokens without admitting new executables.
    Distinguish exact `.swiftpm` and `Library/org.swift.swiftpm` root mentions
    from their leaf categories and reject root lookalikes. Read only the fixed
    canonical regular `/usr/bin/xcrun` before and after, bounded to 16 MiB;
    expose only scalar size/SHA256/equality/allowlisted-error facts. Missing,
    alias, changed or malformed identities remain unknown. Preserve the reviewed
    tool table, executable policy and every acceptance gate. Preserve the three
    summary/stream rows and add at most 32 typed nonempty-line rows per stream,
    from the existing one-MiB prefix with at most 2,048 scanned bytes per line.
    Retain only fixed operation-word/reason/component/suffix/input-role labels,
    explicit bounded error-domain/code facts, counts and line hashes. Every
    unrecognized line remains represented by unknown counts, subject to explicit
    line/row truncation. No raw words, basename/path fragments or URLs escape;
    reject malformed enum, integer, boolean and identity fields. Keep lexical
    configured-root matching separate from filesystem access. Same-line
    permission/known-role relations establish no cause or permission grant.
    In both short and ordinary Xcode plans, copy the child environment and set
    `SWIFTPM_MODULECACHE_OVERRIDE` to the already created/writable owned `swift`
    directory; a supplied override cannot redirect it. Keep HOME, caller env,
    arguments, profile, directories, helpers and budgets unchanged. The minimal
    environments for Pod, Metro, Hermes and runtime remain unaffected. Bind the
    cache-only choice to the pinned public ManifestLoader environment/argument/
    inner-sandbox source; qualify embedded source equivalence and require actual
    short-build success before the next ordinary acceptance attempt.
    Diagnostic completion never counts as candidate, RN runtime or publication
    acceptance, and the historical failed ordinary runs remain failed evidence.

Run the contribution, CI-tooling, packaging, native-tooling, compatibility and
traceability checks. Report hosted/native execution and external account gates
separately from local fixture tests.

---
id: SPEC-0050
title: GitHub verification, package delivery and documentation hosting
type: spec
status: draft
owner: contact@btk-consulting.fr
created: 2026-11-26
updated: 2026-12-02
parents: [ARC-0001]
satisfies: [REQ-0048, NFR-0005]
depends_on: [SPEC-0044, SPEC-0045, SPEC-0046, SPEC-0047, SPEC-0041, ADR-0035]
tags: [distribution, tooling, documentation]
---

# SPEC-0050: GitHub delivery

## Scope and authorization

The operator requested GitHub CI to check, build and publish all three npm
packages and host the public documentation on GitHub Pages. The operator chose
MIT for first-party code. Preserve third-party notices and accepted decisions.
Prepare workflows and tooling; this request does not execute a publication,
commit, push, account configuration or repository migration.

Subsequent operator instructions authorized a complete local/GitHub history
reset, the `hoyadb/hoyadb` public destination, and committing/pushing verified
delivery work. Main starts at a new root commit; the previous local history was
preserved in a verified external Git bundle. GitLab's server history is untouched.

## Acceptance before implementation

- Preserve every existing GitLab verification command, adding fresh packed npm
  consumer checks. Fetch locked dependencies before offline execution on clean
  runners. Build ordinary WASM before JavaScript tests and package construction.
- Give pull-request jobs read-only access, no secrets and no persistent native
  runners. Pin external actions to verified full commit hashes. The final CI
  status must reject failed, cancelled, missing and skipped prerequisite jobs.
- Release only a strict vMAJOR.MINOR.PATCH tag reachable from main, with matching
  package versions, MIT metadata and the root license. Run CI for that exact ref.
  Use the existing native builders, provenance/notice validators and RN packer;
  never recertify an older binary or suppress a failed gate.
- Use a reviewed native runner for the existing locally pinned Apple/Android
  recipes. Its required tools, paths, caches and runtime acceptance remain explicit
  provisioning/release gates. No mobile conformance is inferred from host tests.
- Select all four existing Android builder targets for hosted release AARs:
  `x86_64`, `arm64-v8a`, `armeabi-v7a` and `x86`. Match each provider, Rust target
  and API24 NDK compiler, including ARM32's `armv7a` compiler spelling. Keep
  exact export, ELF, source and notice checks. Additional slices do not inherit
  historical runtime or compatibility results from the two retained baselines.
- Publish tested client/testing/RN tarballs to npm with provenance, Android to
  Maven Central with complete metadata, signatures and checksums, and versioned
  Apple binaries to GitHub Releases. Keep registry credentials in publishing jobs.
  Namespace ownership and account setup are external prerequisites, not assumptions.
- Build Pages with the complete existing documentation verification and browser
  checks before deployment. Keep its reviewed native runner away from PR events.
- Keep the root npm coordinator private. Include MIT in each distributed package;
  retain the third-party license closures. Review the RN manifest metadata change
  independently of its unchanged runtime exports before updating the source pin.
- Replace the active native notice validators' former no-license requirement
  with the selected MIT identity and hash-bound license text. Retain all
  third-party classification, byte-identity, provider and lock checks. Historical
  packets remain unchanged; later source packaging requires fresh evidence.

TC-0054 covers the executable validation and workflow contract. Account setup and
actual hosted/mobile execution must be reported separately from local validation.

## Hosted-run regression acceptance

The initial hosted run found an exhaustive-match compile failure in the shared
experimental command fixture. Its status formatter must preserve every core
state, including `Discarded` as `"discarded"` (SPEC-0040). A table regression
test must cover all state spellings, and both native and browser spike gates
must compile without suppressing the exhaustive match. This changes only the
fixture translation; core storage and public SDK contracts remain unchanged.

Android consumer guard unit tests must use task-owned synthetic compiler/runtime
files with real digests, never require the developer's installed toolchain.
Compiler drift, runtime drift and Java injection must each fail with their own
guard reason before any subprocess activation. Production toolchain review and
native execution gates remain unchanged.

Warning-denied browser compilation must register the existing shared migration
backfill, tombstone mapping-target and rolled-back sent-cancellation regression
cases in the browser harness. Its client must request the added cases and check
their exact result names. Do not silence unused-case warnings or claim browser
execution from compilation alone.

## Android SDK execution from the candidate

Refresh Ubuntu package indexes before installing the existing `libpulse0`
emulator prerequisite in both candidate and Pages provisioning. Candidate
46928583410 passed native packaging but failed this install with a package
archive 404 before SDK execution. A stale-index fixture must fail before this
correction, then execute update before install; a failed refresh must stop
before installation. This fixture is ordering/error propagation evidence,
not an actual hosted package download or Android runtime pass.

After native packaging, the trusted candidate workflow must consume its own
source-bound Maven AAR in the existing independent Kotlin SDK APK fixture.
Require matching run/repository/tag/source identity and complete source/payload
inventories before tool activation and again after execution. Promotion still
requires the entire candidate workflow to succeed; no in-progress run is promoted.

The SDK route does not run the guide builder first. On a clean runner, owned
emulator startup must create its log parent after valid AVD metadata and before
launch. Candidate 46928583410 attempt 2 reached this path but failed opening the
absent log directory before any SDK case or emulator process ran. Reproduce
that exact missing-parent failure with a fresh temporary tree; preserve existing
guide evidence and all startup/device/cleanup assertions. A host fixture proves
initialization only; a fresh actual hosted SDK pass remains required.

Use the existing Ubuntu Android provisioning pattern and owned AVD, with the
explicit discoverable port 5584. Preserve local default 5588 and reject invalid
explicit ports before ADB. Require actual x86_64/API37/16384-byte device facts,
the complete SDK matrix, separate-process restart and successful owned-app removal.
Keep the existing 900-second boot/fixture and 30-second ADB limits. Stop only the
launched emulator; retain result/build evidence, excluding raw emulator
logs and synthetic signing files. This is manual Kotlin SDK APK acceptance,
not RN/Hermes, ordinary Gradle or physical-device certification.

## Packed-browser diagnostic workflow

Allow manual observation only from main, with read-only repository permissions,
the reviewed Mac/native-tools profile and the existing native-job concurrency
group. Bind the exact checked-out commit and clean source/generated fixture
inventories before and after the unchanged browser test. Retain diagnostic logs
and inventories after failure. This workflow has no deployment, publication or
release-admission role; full Pages and candidate gates remain required. Normal
CI also runs the consumer-server regression, including its owned one-shot trace.

## Rollback

Remove only these workflows/tooling and restore release metadata together. Keep
GitLab CI and pre-existing working-tree edits. Registry publication is not an
automatic rollback operation; released versions are never overwritten.

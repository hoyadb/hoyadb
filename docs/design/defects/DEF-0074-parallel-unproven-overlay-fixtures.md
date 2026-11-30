---
id: DEF-0074
title: Parallel overlay fixtures compete for the unproven coordinator
type: defect
status: draft
owner: contact@btk-consulting.fr
created: 2026-12-01
updated: 2026-12-01
parents: [SPEC-0037]
affects: [SPEC-0037]
regression_for: [TC-0041]
tags: [tests, concurrency, tooling]
---

# DEF-0074: Parallel unproven overlay fixtures

## Symptom and confirmed cause

The Linux release coverage run for PR #16 failed
`si_o02_overlay_transcript_equals_snapshot_staging` at the shared opener with
`CommandError::Busy` ([failed run](https://github.com/hoyadb/hoyadb/actions/runs/46537188607)).
The same [overlay test binary](../../../crates/hoyadb-storage-memory/tests/overlay_cases.rs)
also runs `si_o02_self_relation_scope_queries_equal_the_committed_store`.
Both create `Unproven` adapters and assume their process-wide coordinator is
idle. They can overlap under Rust's parallel test harness. The fixture comment
promising that only one test uses this coordinator is no longer true.

[ExecutionCoordinator::for_database](../../../crates/hoyadb-core/src/command/execution.rs)
deliberately shares the global coordinator
for unproven ownership. The separate SI-A07 test asserts its `Busy` protection;
this is test-fixture interference, not permission to change that contract.

## Regression and acceptance before correction

Keep the existing transcript, pinned-output and self-relation assertions. Run
all unproven overlay scenarios sequentially inside one test, matching the
established single-test fallback fixture pattern. Independent Exclusive-memory
cases remain parallel. Do not retry failed assertions, change the coordinator,
reduce test threads globally or lower coverage thresholds.

The hosted failure is the existing regression's RED. Verify the corrected
overlay binary under parallel release execution, retain the SI-A07 rejection
test, and run the complete hosted coverage gate before claiming acceptance.

## Correction and verification

The existing unproven self-relation assertion now runs after the snapshot
transcript in its sole process-wide fixture test. Both adapters retain the
same expected self-relation results; no assertion or production code changed.
Fifty uninstrumented local runs before correction did not reproduce the race;
the hosted instrumented failure remains the observed RED.

All five focused release tests pass after correction, including SI-A07. The
same five tests pass with cargo-llvm-cov 0.9.1 release instrumentation and four
test threads. Memory all-target clippy and workspace formatting pass. The full
hosted coverage run remains pending; this focused run is not a coverage-floor
measurement or a complete release acceptance result.

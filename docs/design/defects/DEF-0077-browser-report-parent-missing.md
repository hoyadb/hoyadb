---
id: DEF-0077
title: Browser application acceptance cannot write its report on a clean checkout
type: defect
status: draft
owner: contact@btk-consulting.fr
created: 2026-12-01
updated: 2026-12-01
parents: [SPEC-0042]
affects: [SPEC-0042, SPEC-0052]
regression_for: [TC-0046, TC-0056]
tags: [documentation, tooling, browser, regression]
---

# DEF-0077: Missing browser report parent

## Observed failure

[Pages run 46585645160](https://github.com/hoyadb/hoyadb/actions/runs/46585645160)
passed actual Kotlin execution, evidence admission, Swift and C. Its real Chrome
application acceptance then failed with `ENOENT` while writing
`target/binding-application/browser.json`. The script never creates that parent;
an existing local output directory masks the clean-checkout failure. Pages
correctly remained blocked.

## Acceptance before correction

Run the unchanged real application/worker/protected-OPFS checks from a fresh
task-owned checkout view with no target directory. The script must create its
report parent and persist the actual passing result. Retain the report under
the normal repository output path only after successful execution and parsing.
Keep the disposable browser profile and all existing assertions and cleanup.
Record the regression runner as a verification input and run it as the actual
browser acceptance command, without requiring Chrome in pure unit-test jobs.

No database, package API, dependency, user store or deployment gate changes.
The regression must first reproduce this exact filesystem failure with real
Chrome; a missing browser or WASM asset is setup failure, not that regression.

## Local verification

The new real-Chrome regression failed with that exact `ENOENT` in a fresh
checkout view, then passed after adding recursive parent creation. All existing
application/worker/protected-OPFS assertions remain in the original driver.
The added source-hash expectation also failed before the runner was recorded.
All 89 documentation unit tests, public traceability tooling tests, formatting,
workflow lint and trace/RTM checks pass. Fresh hosted execution and deployment
remain required; this result does not resolve the earlier intermittent guest
restart loop or certify ordinary mobile application support.

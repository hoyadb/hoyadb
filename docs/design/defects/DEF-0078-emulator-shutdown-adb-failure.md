---
id: DEF-0078
title: ADB shutdown errors can leave the owned emulator process running
type: defect
status: draft
owner: contact@btk-consulting.fr
created: 2026-12-01
updated: 2026-12-01
parents: [SPEC-0043]
affects: [SPEC-0043]
regression_for: [TC-0047]
tags: [documentation, tooling, cleanup, regression]
---

# DEF-0078: Emulator shutdown fallback

## Observed control-flow defect

Independent review found that `stop_emulator` queries ADB ownership and sends
`emu kill` before its process fallback. An ownership lookup or shutdown command
raising an exception bypasses that fallback, leaving the runner's launched
process alive. This is a cleanup defect; it does not explain the hosted guest
userspace restart loop. Existing tests cover foreign serial ownership and an
already exited process, but not ADB failure during cleanup.

## Acceptance before correction

Reproduce ownership-query and shutdown-command exceptions with an owned process.
The original error must remain visible after killing and reaping that process.
Do not send a console shutdown command unless current AVD ownership matches.
Preserve successful graceful shutdown and its existing timeout fallback, leave
foreign serials and the shared ADB server untouched, and change no boot budgets,
readiness checks, evidence admission or publication gates.

## Verification

Six ownership/shutdown exception cases failed because the process remained
alive, then passed after moving its kill/reap fallback into `finally`. The
original exception remains visible. Graceful success, graceful timeout and
foreign-serial cases pass. A disposable real Python child also stopped and was
reaped under an injected ownership timeout; no emulator or shared ADB server
was used for that control.

All 91 documentation tests, 42 CI-tooling tests, 13 traceability-tool tests,
formatting, actionlint and trace/RTM checks pass. The disposable GPG fixture
requires its sandbox socket permission; its full CI-tooling suite passed with
that permission. Hosted verification remains required. No claim about
intermittent boot reliability or platform conformance follows from this fix.

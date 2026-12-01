---
id: DEF-0075
title: Hosted documentation emulator boot times out without usable diagnostics
type: defect
status: draft
owner: contact@btk-consulting.fr
created: 2026-12-01
updated: 2026-12-01
parents: [SPEC-0052]
affects: [SPEC-0052, SPEC-0043]
regression_for: [TC-0056, TC-0047]
tags: [documentation, tooling, emulator, diagnostics]
---

# DEF-0075: Hosted emulator startup diagnostics

## Observed failure and evidence

[The hosted documentation run](https://github.com/hoyadb/hoyadb/actions/runs/46541952989)
passed its native, Kotlin, Rust, JavaScript and TypeScript builds, then timed out
waiting for Android boot after 900 seconds. Its emulator log was not retained,
so the precise remote boot cause is unknown. A fresh task-owned local AVD made
with the same creation command booted in 102 seconds with 16384-byte pages.

One confirmed configuration gap is that console port 5588 uses ADB port 5589,
outside ADB's default scan range ending at 5585 (`adb help` and the emulator's
own warning). Existing local connections are not evidence of fresh-host
discovery. This gap is not claimed to be the sole cause of the remote timeout.

## Acceptance before correction

1. CI explicitly selects an even console port in 5554–5584. Keep the existing
   local default unless configured; reject malformed explicit ports before
   device interaction. A foreign AVD on the selected serial still rejects.
2. Preflight the task-owned x86_64 API37/16KiB AVD before expensive documentation
   builds, with a five-minute health budget. Boot health never creates a guide
   execution report. The actual guide retains its 900-second boot budget and
   still requires real execution and its completion marker.
3. On startup exit or timeout, retain bounded diagnostics for this process and
   serial only. Redact authentication keys, tokens and proxy fields before
   printing/uploading. Reap only the emulator process this runner launched;
   leave the shared ADB server and foreign AVDs alone.
4. Run all native examples, browser checks and site verification before Pages
   upload/deployment. Do not infer platform execution from preflight success.

Regression coverage belongs to `docs/public/test_kotlin_runner.py`; the final
hosted run must establish whether the new CI setup actually boots and executes.

## Correction verification (2026-12-01)

The explicit-port, startup failure/redaction, process reaping and probe ownership
cases pass. All 62 documentation tests, 39 CI tooling tests, actionlint, formatting
and public trace/RTM checks pass. An actual local `HOYADB_EMULATOR_PORT=5584
python3 docs/public/run_kotlin.py probe` passed on x86_64/API37/16KiB and stopped
its own process. This boot result is not guide execution or hosted acceptance;
the next full Pages run remains required.

Review of the actual owned emulator log found both `pubkey` and `public key`
authentication labels. The latter was initially missed; a synthetic regression
failed before the filter was corrected. Both observed labels are now redacted.

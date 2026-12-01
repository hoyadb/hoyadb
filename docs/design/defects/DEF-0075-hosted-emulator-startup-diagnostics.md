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

## Renderer result and target-metadata control (2026-12-01)

[Control 46738077961](https://github.com/hoyadb/hoyadb/actions/runs/46738077961)
failed all four normal 300-second boot probes: twice with forced SwiftShader
and twice with automatic software rendering (Lavapipe/SwANGLE). The identical
generated-config hashes and paired logs do not support changing the production
renderer. Every sample reports an effective graphics API level of 3, not 37.

The passing local generator is command-line tools 23.0 and produces
`target=android-37.0`. An
[upstream tool-lifecycle report](https://github.com/dotnet/android/issues/12137)
identifies older generators writing `android-0` for dotted API metadata. That
is a hypothesis for this repository until the runner's actual sibling `.ini`
and `config.ini` target fields and installed generator revision are captured.

The next isolated control records those fields before updating the generator,
installs the catalog-listed command-line tools 23.0, then creates two fresh
AVDs and requires valid sibling targets and real normal boot probes. It changes
no emulator, image, GPU flag, memory, timeout or ownership/readiness check and
produces no guide evidence. Main and ordinary Pages remain unchanged pending
these results and full real guide acceptance.

## Renderer control acceptance (2026-12-01, before correction)

Pages runs 46595530128 and 46733776773 retain repeated `surfaceflinger`
SIGABRT exits followed by zygote restarts. The latter records 11 zygote starts,
10 exits and no adbd start within the sampled first MiB. No initiating fatal
message was found; this is not merely evidence of healthy slow boot.

Compare forced `swiftshader` with the documented automatic `software` selector
on one Ubuntu KVM host in alternating order, twice each. Keep emulator/image,
fresh task-owned AVD creation, read-only mode, 4096 MiB, 300-second probe, three
consecutive readiness checks, x86_64/API37/16KiB checks and process cleanup the
same. This diagnostic branch cannot export guide evidence or publish anything;
its workflow has read-only repository permissions and retains only bounded,
redacted logs and explicit diagnostic results. A successful diagnostic job means
the observations completed, not that any boot or release gate passed.

The [official emulator release notes](https://developer.android.com/studio/releases/emulator)
document automatic software backend selection and Lavapipe for improved Vulkan
compatibility. This motivates a controlled comparison, not a proven cause or
an approved production flag change. Keep main and ordinary Pages unchanged
until the experiment establishes whether the baseline reproduces and whether
the alternative passes. Actual guide and complete Pages execution remain
required after any accepted correction.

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

## Hosted follow-up and acceptance (2026-12-01)

[Run 46555543017](https://github.com/hoyadb/hoyadb/actions/runs/46555543017)
passed the new macOS tool setup, then timed out in the 300-second early probe.
The retained redacted diagnostics show ADB state `offline`, emulator 37.3.10
and a forced single guest CPU on the four-core Mac runner. Local 37.2.12 passed;
this version/host difference is not proof of the precise guest-boot cause.
The emulator's [CPU selection source](https://android.googlesource.com/platform/external/qemu/+/emu-master-dev/android-qemu2-glue/main.cpp)
unconditionally applies the low-core macOS limit, so `-cores` alone is not a
supported fix. The emulator runner recommends Ubuntu KVM for CI execution.

Run the real Kotlin guide in a trusted Ubuntu KVM job. Retain the same x86_64,
API37/16KiB, completion, ownership and cleanup checks. Keep Swift/C on macOS.
Pages must depend on both jobs and admit only current-commit, current-helper
Kotlin source/artifact hashes, a zero exit and the real completion log. On CI,
the producer must be the Kotlin job in this same repository/workflow run/ref.
Reject stale, missing, mutated or foreign-run evidence and extra export members.
Export only the verified payload and guide log, never raw emulator logs.
Local verification continues to build/run Kotlin normally unless evidence
admission is explicitly selected. This change does not relax RN app gates.

## Local boot-readiness regression (2026-12-01)

The first local execution of the Linux-evidence changes built successfully, then
failed with ADB exit 255 while creating the guide's owned temporary directory.
The captured guest kernel log showed `sys.boot_completed=1` followed by ADB
restarts during USB initialization. One successful property read therefore did
not establish stable transport readiness. No passing execution report was written.

A regression reproduced premature acceptance after the first read. Startup now
requires three consecutive successful owned-AVD and boot-property checks, five
seconds apart; a nonzero ADB exit or timeout resets readiness. Startup budgets,
guide assertions and single execution remain unchanged. Actual guide execution
and hosted KVM acceptance still need fresh results after this correction.

## Linux prerequisite follow-up (2026-12-01)

[Run 46565258559](https://github.com/hoyadb/hoyadb/actions/runs/46565258559)
reported `emulator -version` exit 127 because `libpulse.so.0` was absent.
Preflight printed the failed check but continued. KVM reported usable, then
the guest stopped progressing near its first-stage mount and the probe timed
out. The missing library is confirmed; it is not established as the sole cause
of that later boot stall.

Install Ubuntu's `libpulse0` before invoking the emulator. Both version and
acceleration checks must succeed before boot is attempted; a nonzero result
must reject immediately without starting a device or recording guide success.
Retain the same startup budgets and runtime assertions. Fresh hosted execution
must determine whether the guest can boot with its host prerequisites present.

## Remaining hosted boot and diagnostic context (2026-12-01)

[Run 46567948737](https://github.com/hoyadb/hoyadb/actions/runs/46567948737)
passed emulator version and KVM checks after the library correction, then timed
out again. The retained tail ends during early guest initialization; it omits
the emulator's host setup messages. The precise hosted boot cause is unknown.

Controlled local probes with the official checksum-verified 37.3.10 emulator
passed for fresh AVDs using both the installed revision4 image and Google's
current r08 archive. The latter's repository metadata says revision8 while its
embedded `source.properties` says revision7. Both probes required x86_64,
API37 and 16KiB pages and cleaned up their own processes. These local controls
do not establish Linux acceptance or justify blaming either version alone.

Before another hosted attempt, record the installed emulator/image metadata
and retain bounded beginning and end context, with the same authentication
redaction. Discard partial lines at byte boundaries so a long authentication
field cannot lose its identifying label and expose its suffix. Synthetic tests
must reject missing early context and boundary-field disclosure. No observed
credential disclosure is claimed. Keep every boot/execution/deployment gate.

## Explicit API37 memory profile (2026-12-01)

The passing local r08 probe reports an increase to 4096MB and guest kernel
memory `3994464K/4193744K available`. The failed hosted probe still relies on
AVD defaults; its effective allocation and generated hardware profile were not
retained. Do not claim a particular CI RAM size from the small kernel tables.

Google's [emulator release notes](https://developer.android.com/studio/releases/emulator)
require at least 4GB for API37. Request `-memory 4096` explicitly, record selected
generated AVD settings before boot, and extract only the numeric early kernel
memory summary for failure diagnostics. Bound that scan to the first MiB and
retain the same redacted head/tail context. Do not add a guessed available-memory
threshold: kernel-reserved memory makes that different from configured RAM.
Fresh hosted boot and actual guide execution remain the acceptance gates; this
resource configuration is not yet a confirmed explanation of the timeout.

## Distinguish stalled startup from a slow cold boot (2026-12-01)

[Run 46575327002](https://github.com/hoyadb/hoyadb/actions/runs/46575327002)
confirms generated RAM96M, CPU2 and the current r08 image (embedded revision7).
The explicit override actually supplies 4GB: kernel memory is
`3729576K/4193744K available`. Guest initialization reaches system services at
294 seconds, but ADB remains offline and the five-minute preflight fails.
Fresh local controls pass with that image, CPU2 and explicit 4GB; this does not
prove hosted startup will finish within either existing budget.

Record only numeric effective CPU/RAM/heap settings and owned guest service
start/exit counts from the bounded log scan. Include whether that sample
observes the boot-completed action. A manual, default-off observation may run
only after failure, with the original 900-second guide boot budget. It prints
actual elapsed time and device facts, stops its owned process, and creates no
guide receipt. It cannot change the failed job or admit Pages/publishing.
Preserve the normal 300-second preflight and all actual execution gates.

The local 37.3.10 experiment confirms `-verbose` exposes effective CPU2,
RAM4096 and heap576 and still boots. Combined terminal kernel/Logcat flags
conflict; a separate Logcat file avoids that conflict, but the image denies
its boot-time Logcat service permission to start. A synthetic guest message
was not captured. Do not enable that unsuccessful capture or change SELinux.
Regression tests must cover missing/invalid numeric settings, middle-of-log
service events, bounded redaction and the failure-only observation boundary.

## Confirmed guest restart loop (2026-12-01)

[Run 46582136057](https://github.com/hoyadb/hoyadb/actions/runs/46582136057)
records effective CPU2/RAM4096/heap576, matching the passing local control.
Its bounded guest sample contains 11 Zygote starts and 10 exits, no adbd start
and no boot-completed action. A longer timeout alone does not explain that
restart loop. The precise crash cause is still unknown; head/tail output omits
the intervening exit details. Do not retry an unchanged longer boot as a fix.

Retain a separate complete-line sample of at most the first MiB of this owned
startup log, applying authentication redaction before any output-size bound.
Cap the UTF-8 artifact to one MiB too, dropping any partial final line. Upload
only the two explicitly named sanitized text files, never the raw log or a
directory/glob. A synthetic middle-of-log failure must survive in the sample;
authentication fields and a long field crossing the input boundary must not.
This changes diagnostics only, without modifying guest security or any gate.

A fresh local control of the documented emulator `-shell` flag did not observe
execution of its synthetic read-only identity/log command within 180 seconds.
It killed and reaped only its own process. This unsuccessful console option is
not enabled in CI; the image's security settings remain unchanged.

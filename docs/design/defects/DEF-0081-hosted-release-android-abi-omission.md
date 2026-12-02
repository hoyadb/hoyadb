---
id: DEF-0081
title: Hosted release omits the Android ABIs required by the existing consumer
type: defect
status: draft
owner: contact@btk-consulting.fr
created: 2026-12-02
updated: 2026-12-02
parents: [SPEC-0050]
affects: [SPEC-0050]
regression_for: [TC-0054, TC-0036]
tags: [distribution, android, packaging, regression]
---

# DEF-0081: Hosted Android ABI omission

## Observed failure

The current release recipe builds and packages only `x86_64` and `arm64-v8a`.
The independently inspected local candidate AAR contains exactly those two
slices. The existing consumer requires `armeabi-v7a`, `arm64-v8a`,
`x86` and `x86_64`; its unchanged ABI guard therefore cannot accept that AAR
for a default build. The verified [official RN 0.86.3 source archive](https://registry.npmjs.org/react-native/-/react-native-0.86.3.tgz)
also declares those four default architectures in `ReactAndroid/build.gradle.kts`.
Its SHA256 is `04e0ef4284ef9e2fb94075b0f98c6371d12ea1b31c2e42540a900a1e86ea46f5`.

The provider, JNI builder and certified AAR packager already support explicit
four-ABI selection. The omission is in `tools/ci/native.sh`, not a missing Rust
target mapping or a request to narrow the application's ABI configuration.

## Acceptance before correction

Execute the actual release shell recipe with task-owned fixture tools. Record
its commands and build environment without running a compiler. Require all
four Rust targets, matching API24 NDK compiler names (including ARM32's distinct
`armv7a` compiler spelling), per-ABI providers and JNI links, and the same four
ABIs in the final packaging command. First observe failure with the current
two-ABI recipe. The fixture proves orchestration only, never native acceptance.

Build the two missing slices from current source after the shared native slot
is released. Preserve export, ELF, current-source, production-class and notice
guards. Keep the historical two-slice compatibility baselines unchanged; inspect
the additional slices against the existing exact C/JNI export allowlist.
Package all four slices with the existing final certificate checks. Retain
per-platform runtime limits; compilation alone cannot establish 32-bit runtime
support. A new hosted candidate is required after the recipe change.

## Verification

The fixture-driven shell regression first failed because the recipe omitted
`armv7-linux-androideabi` and `i686-linux-android`. With the correction it passes
all four target/compiler/provider/JNI/export and final packaging assertions.
The fixture runs no real compiler or package builder. At fixture verification,
fresh native compilation, certified four-slice packaging and independent runtime
evidence were pending the native-slot handback.

## Fresh local native verification — 2026-12-02

After the explicit slot handback, the complete corrected native recipe passed
in 937 seconds, including 114 Swift tests, fresh Apple artifacts and all four
Android libraries. Each Android slice passed the eight-symbol export check;
the two retained historical comparisons also passed. Final packaging retained
the production-class, current-source, notice and ELF gates.

The independently checked local AAR SHA256 is
`9a31ccab5350b4c995b012cbee52fc35d2eb3bd1bd50e0284fa3e4414dece245`;
its final certificate SHA256 is
`3116b9b9c1590088c8a8e1f4e17662d35173cc53d37d3c546bee13c8394724af`.
Its 46 members match the certificate, with exactly the four selected JNI
libraries. All 16 recorded ELF inspections were repeated successfully against
the actual outputs. The reviewed source/tool bindings and at-least-16KiB LOAD
alignments match. Fresh independent Kotlin and Android32 probe APK builds passed.

The existing Android32 probe subsequently passed seed, parent, child and restart
phases in eight distinct 32-bit processes on the owned API30/4KiB image: direct
`x86` and `armeabi-v7a` through that image's `libndk_translation.so` bridge.
Its task applications and disposable AVD were cleaned up. This is narrow C/JNI
runtime evidence, not physical ARM32 or complete SDK conformance.

The separate independent Kotlin consumer reached the owned API37/16KiB device,
but APK installation exceeded the existing 30-second ADB command limit before
any SDK case executed. That failed attempt is retained; no SDK runtime pass is
inferred from compilation or the Android32 probe.

These are unpublished local artifacts. Complete matching-artifact SDK acceptance
and a new hosted candidate from the merged recipe remain separate release
requirements; no completed publication or physical-device support is claimed.

A later diagnostic cold boot exceeded the unchanged 900-second boot limit
before any SDK command ran. Its owned emulator was stopped and reaped; the
earlier installation failure remains unresolved. The candidate workflow now
prepares independent SDK acceptance against its own final AAR on the existing
hosted Linux Android runner. Source/payload identity, actual device facts,
complete runtime/restart and owned cleanup must pass; local guard tests and
the independent application's successful default four-ABI build do not supply
that runtime result.

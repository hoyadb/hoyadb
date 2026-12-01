---
id: SPEC-0052
title: Reproducible hosted release candidates and remote Swift distribution
type: spec
status: draft
owner: contact@btk-consulting.fr
created: 2026-11-30
updated: 2026-12-01
parents: [ARC-0001]
satisfies: [REQ-0048, NFR-0005]
depends_on: [SPEC-0050, SPEC-0047, ADR-0034, ADR-0035]
tags: [distribution, tooling, security]
---

# SPEC-0052: Hosted release candidates

## Scope and acceptance before implementation

The operator requested verification, builds, publication and Pages on GitHub,
provided registry secrets and confirmed that Sonatype has verified `dev.hoyadb`.
Those statements do not prove credential permissions, successful signing or
native runtime acceptance. Preserve unrelated documentation and branding edits.

1. Use GitHub-hosted Intel macOS for Apple builds. Install pinned build inputs
   explicitly; no developer account, local checkout path or persistent private
   cache may be required. Keep untrusted jobs isolated from publishing secrets.
   Use the documented Intel macOS 26 image with Xcode 26.5 (17F42) and LLVM
   20.1.8 for WASM C compilation (DEF-0076). Retain the actual two-copy Swift
   import check and every existing packaging/provider check. A local pass with
   that compiler is not hosted acceptance or older-Xcode compatibility proof.
   Documentation's Android execution uses a separate Ubuntu KVM job; admit
   only its same-run/current-commit verified evidence before the macOS site
   build. This changes neither native release nor ordinary RN app gates.
   A default-off manual boot observation may run only after a failed Pages
   preflight, retaining the failed job and all dependent gates. It measures
   a fresh owned boot within the existing 900-second guide budget, validates
   actual device facts and cleans up without creating guide evidence. Keep
   the normal preflight at 300 seconds. Bounded failure diagnostics summarize
   numeric effective hardware and sampled guest service events (DEF-0075).
   Retain a separate complete-line, authentication-redacted startup sample,
   bounding input and UTF-8 output to one MiB each. Upload only the two named
   sanitized text files; raw logs and directory/glob uploads remain forbidden.
2. Resolve Android SDK/JDK/compiler/runtime locations from explicit tool roots
   without changing the approved archive hashes or allowing Java injection.
   A relocated compiler is accepted only when its reviewed closure matches.
3. Keep source, dependency, notice, provider, export, ABI and installed-consumer
   checks. Fresh provider evidence must inspect the newly built libraries and
   verify the approved provider/symbol policy; copying new digests into old
   evidence is not acceptance. Record build-only and executed targets separately.
4. Build a candidate before generating its remote Swift manifest. Bind the
   manifest's immutable versioned GitHub URL and checksum to that exact ZIP.
   Release promotion must verify the trusted candidate workflow and unchanged
   source inputs; rebuilding a different ZIP requires a new checksum and review.
5. Resolve the audited SQLCipher/SQLite, Kotlin build-plugin and Guava advisory
   matches using reviewed upstream releases and compatibility tests. Keep
   SQLCipher format-4 key/profile behavior and wrong-key nonmutation guarantees.
   Preserve accepted ADR bodies and record any superseding dependency decision.
6. Restrict release environments to main and require publication review. Enable
   private vulnerability reporting and document the actual channel. Test registry
   authentication and signing without publishing a package as a probe.
   This check is independently dispatchable before creating an immutable tag
   and does not require candidate artifacts. It uses the same protected
   environments and checks as release promotion.
7. Release only after fresh hosted verification, installed package checks,
   required native runtime acceptance and review of the final source cut. Tags
   and published versions are immutable. Never overwrite a release on retry.

TC-0056 records regression and integration acceptance. Existing passing CI is
not evidence that these new release gates have executed.

## Rollback

Revert the delivery changes with the original keys, application stores and
published artifacts preserved. Revert dependency changes only after checking
format compatibility; do not restore a known vulnerable release as a fix.

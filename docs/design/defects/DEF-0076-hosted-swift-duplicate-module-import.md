---
id: DEF-0076
title: Hosted Xcode 26.3 rejects duplicate Swift package manager module maps
type: defect
status: draft
owner: contact@btk-consulting.fr
created: 2026-12-01
updated: 2026-12-01
parents: [SPEC-0052]
affects: [SPEC-0052, SPEC-0033]
regression_for: [TC-0056, TC-0036]
tags: [distribution, swift, tooling]
---

# DEF-0076: Hosted Swift module import

## Observed failure

[Hosted candidate 46542876140](https://github.com/hoyadb/hoyadb/actions/runs/46542876140)
built the XCFramework and passed its other four packaging checks. The existing
`test_two_package_manager_copies_import_one_module` failed on Xcode 26.3 with
`redefinition of module HoyaNative` during the SDK stdint import. That same
unchanged check passes locally with Xcode 26.5 (17F42), Swift 6.3.2.

[React Native's upstream diagnosis](https://github.com/react/react-native/commit/4a6620703c30b3f53917812720528684838d3bbf)
records this Xcode 26.3 duplicate-module behavior and tolerance in 26.5+.
This corroborates the compiler-profile hypothesis; our fresh hosted run must
establish the result for this package.

## Acceptance before correction

Select the officially available `macos-26-intel` image and Xcode 26.5 (17F42),
matching the successful local compiler profile. Select that image's documented
Homebrew LLVM 20.1.8 explicitly for WASM C compilation; retain the independently
pinned Rust LLVM tools used for provider review. Do not remove, suppress or
alter the existing two-copy Swift import, provider, notice, API, runtime or
Pages checks. Full hosted native and documentation runs remain required.

The current image/tool inventory is published by
[GitHub](https://github.com/actions/runner-images/blob/main/images/macos/macos-26-Readme.md).
The local LLVM 20 executable is not installed; the hosted WASM build must verify
that compiler selection. This CI change does not establish mixed-manager
compatibility with Xcode 26.3 or add an Apple runtime support claim.

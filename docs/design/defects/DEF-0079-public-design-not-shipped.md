---
id: DEF-0079
title: Hosted documentation omits the approved mint-cyan identity
type: defect
status: draft
owner: contact@btk-consulting.fr
created: 2026-12-01
updated: 2026-12-01
parents: [SPEC-0041]
affects: [SPEC-0041, UX-0003]
regression_for: [TC-0045]
tags: [documentation, design, deployment, regression]
---

# DEF-0079: Approved documentation identity not shipped

## Observed mismatch

The operator reported that the hosted documentation does not match the approved
logo and design. On 2026-12-01 the live verification report identified commit
`2f61c3b35a7a252f3198eb87a4b6b08eb1386eed`; its stylesheet omitted the mint-cyan
identity and `assets/hoyadb-mark.svg` returned HTTP 404. The prepared visual
changes, design contracts and regression tests remained in the local working
tree, so clean GitHub checkouts could not ship them.

## Acceptance

Ship the existing operator-selected design: dark neutral reading surfaces,
mint-cyan SVG header mark and favicon, solid readable accents, the matching
homepage card and current-page navigation. Preserve every reading path, example
and provenance label, offline search, print readability and current contrast
thresholds. Keep unused image explorations and organization-avatar work intact.
No database, dependency, package publication or platform-support change.

The palette and logo regressions must fail against the old committed source
and pass against the prepared design. Run the full documentation verification
and browser inspection, including all pages at 320px and the homepage at
768/1440px. After normal protected CI and Pages deployment, verify the live
source commit, stylesheet and SVG hashes rather than relying on a local preview.

## Evidence

The old committed source fails the existing design checks with a white page
palette and missing SVG. The prepared working tree passes all 91 documentation
unit tests and all 31 full verification commands, including actual Kotlin,
Swift, C and browser application execution. The site build resolves all local
links across 35 pages. Real Chrome inspection passes logo/favicon loading,
current navigation, offline search, print states and responsive checks; desktop
and phone screenshots were inspected. Formatting, actionlint, traceability and
the current generated matrix pass.

These are local results with their recorded source hashes. Hosted acceptance
requires the normal protected CI and Pages workflow, followed by comparison of
the live commit, SVG and stylesheet hashes; local proof is not deployment proof.

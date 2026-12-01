---
id: SPEC-0041
title: Executable public HTML documentation
type: spec
status: draft
owner: contact@btk-consulting.fr
created: 2026-10-27
updated: 2026-12-01
parents: [ARC-0001]
satisfies: [REQ-0047]
depends_on: [API-0004, API-0005, API-0006, API-0009, API-0010, API-0011, UX-0003]
tags: [documentation, public-html, executable-examples]
---

# SPEC-0041: Executable public HTML documentation

## Need and scope
The operator requests complete HTML documentation: getting started, concepts,
practical guides and public reference, with every example tested and Claude
assistance. Existing Markdown combines implemented APIs and future design.
Provide an offline-readable static site for the current library, built without
new dependencies. Include Rust reference generated from the actual public
crates and SDK declaration reference. Draft-only features are labelled pending.

## Behavior and acceptance
Source pages, executable examples and the build/verification scripts live in
`docs/public/`. The generated site is `docs/public/dist/index.html` (ignored
build output). Navigation, search, responsive layout, source links and a
verification page support the reading flow in UX-0003. No CDN, telemetry or
runtime network request is needed. Code blocks are included from tested files;
no handwritten untested example is represented as working code. Reference
signatures are generated from source declarations or rustdoc.

Coverage includes installation/local packages, CRUD, types and schemas, queries,
relations, migrations, observations, commands, durable retries, reconciliation,
entity sync, pull/merge, storage/security, errors, testing and platform setup.
Document public methods and limitations without claiming all planned features
or platform gates are complete. Existing user edits are preserved. No product
API, storage format, dependency, release or user store changes are authorized.
JVM/Android execution remains held; Android reference is descriptive source
reference, with no executable Kotlin example or runtime verification claim.

## Execution matrix and version
Claude assistance means authoring and review assistance; the site has no in-page
AI assistant or network feature. This is the root interpretation of "Use Claude
to help you", not a new product requirement. All displayed examples are runnable
Rust or JavaScript. Rust examples run offline via Cargo in examples.
JavaScript runs with Node against the ordinary WASM built offline by the existing
crates/hoyadb-web/build.sh and exact installed wasm-bindgen CLI; no download occurs.
Swift, React Native and Android pages contain descriptive source references,
not unexecuted application examples. JVM/Android execution remains held.

Every code block identifies executable example or source-only declaration,
source path and verification result. Every page shows the source commit/build
date and unreleased label. The verification report also records source hashes,
commands, actual outcomes and limits. A guide symbol inventory is validated
against generated current reference. Search has an inline index and works on
file:// without fetch/XHR. Structural accessibility checks are supplemented by
a recorded browser check at 320 CSS pixels and keyboard focus. No automated
structural result alone claims WCAG conformance. Persistence examples create and
remove their own temporary directory and use a throwaway fixture key.

## Verification and rollback
TC-0045 specifies tests. Execute every displayed executable example against
real library implementations, not a replacement database. Build all ordinary
Rust public reference pages, check site-local links and fragments, escaping,
example inclusion, search and accessibility structure. Claude reviews content
and API coverage. Record actual commands and outcomes on the site. A compile
error is setup failure, not a behavioral RED. Removing only these new docs and
tooling reverses this change; no user data or library behavior changes.

## Binding-first correction

Operator feedback supersedes the Rust-first entry flow. SPEC-0042/API-0012 and
TC-0046 require implementation of the original-style JS application layer and
a short app-first tutorial. Named source regions may be displayed separately
when the complete source file executes in the verification run. Low-level
Facade/WASM testing bootstrap belongs in advanced embedding material, not the
first binding example. No platform execution hold is lifted.

## Per-binding quickstarts
SPEC-0043/TC-0047 add language-aware coloring and explicit getting-started guides
for every binding. Executed native examples use local artifacts and record their
hashes. Where execution is held, source-checked snippets carry an explicit
not-executed label and reason. This replaces the initial native-reference-only
presentation restriction; it does not lift a platform execution hold.

## Documentation visual refresh — 2026-11-26
The operator requested design inspiration from https://www.monstera-app.com/.
Adapt its botanical green, pale panels, rounded cards and spacious hierarchy to
the existing documentation shell, using original CSS and no copied imagery,
fonts or page content. TOK-0001 and CMP-0001/CMP-0004 govern the revised values.
The homepage emphasizes the existing getting-started destination; every page
marks exactly its own navigation link with `aria-current="page"`.

Acceptance: retain every reading path, offline search, example/source labels,
provenance and availability text. Text contrast remains at least 4.5:1 and the
search boundary reaches 3:1. Browser checks cover focus, current navigation,
homepage emphasis and reflow at 320/768/1440 px, with all pages checked at 320 px.
No dependency or library behavior changes. Reverting the stylesheet, shell,
homepage and matching design records restores the previous presentation.

## Validated mint–cyan identity — 2026-11-26
The operator selected the mint–cyan gradient logo after reviewing the original
botanical and monochrome concepts, and authorized the documentation refresh
after logo validation. This supersedes the pale botanical presentation above.
Use the selected h/leaf/database silhouette as a local scalable SVG, a solid
wordmark, dark neutral reading surfaces and restrained mint–cyan gradients on
the identity and homepage primary card. TOK-0001 records the current palette.

Acceptance: the brand link retains a readable name and home destination; the
logo and favicon load offline. Text, search boundaries and focus retain the
contrast thresholds above, including dark text across the primary gradient.
All reading paths, content, execution labels and provenance remain. Print uses
dark text on white with no gradient card fill. Verify file-open search, current
navigation, logo loading and reflow across all configured pages at 320 px, plus
the homepage at 768/1440 px. No dependency, database or publication change.
Rollback restores the earlier shell/styles and matching current token records;
retained concept images and append-only decisions preserve the design history.

## Hosted identity acceptance — 2026-12-01

DEF-0079 records that the approved visual work was absent from committed Pages
source. Include the stylesheet, SVG, shell, design tokens and regression checks
in the delivery change. Confirm the deployed source commit and served SVG/CSS
hashes after the full existing verification and browser gates pass. A local
preview or earlier unbranded deployment does not establish this acceptance.

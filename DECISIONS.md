# Current architecture decisions

| Decision | Contract |
| --- | --- |
| [ADR-0001](docs/design/decisions/ADR-0001-rust-core-wasm-native-bindings.md) | Platform & language — one Rust core, compiled to WASM and exposed via native bindings |
| [ADR-0002](docs/design/decisions/ADR-0002-hoyadb-owns-its-schema.md) | Data model — hoyadb owns its own relational schema |
| [ADR-0003](docs/design/decisions/ADR-0003-pluggable-storage-interface.md) | Storage — one narrow pluggable interface, SQLite-family engine as the default |
| [ADR-0004](docs/design/decisions/ADR-0004-reactivity-set-membership-default.md) | Reactivity — one query object, two modes, set-membership change as the default trigger |
| [ADR-0005](docs/design/decisions/ADR-0005-command-first-sync.md) | Sync mechanism — named commands as the primary write path, entity-diff as fallback |
| [ADR-0006](docs/design/decisions/ADR-0006-authoritative-backend-membership-scoping.md) | Topology & scoping — one authoritative backend, server-computed membership |
| [ADR-0007](docs/design/decisions/ADR-0007-per-field-lww-conflict-default.md) | Conflict resolution — per-field last-write-wins, deletes win, overridable per table |
| [ADR-0008](docs/design/decisions/ADR-0008-implementation-roadmap-validation-spike.md) | Sequence the work as an implementation roadmap whose first step validates the Rust core shape |
| [ADR-0009](docs/design/decisions/ADR-0009-migration-chain-or-reset.md) | Schema migrations — apply an authored chain, otherwise reset the local database |
| [ADR-0010](docs/design/decisions/ADR-0010-client-generated-idempotency-key.md) | Every command carries a client-generated, time-sortable idempotency key |
| [ADR-0011](docs/design/decisions/ADR-0011-ack-receipt-and-outcome-enum.md) | Ack is durable receipt, separate from outcome, surfaced as one transport-agnostic enum |
| [ADR-0012](docs/design/decisions/ADR-0012-correction-via-subscription-and-rollback.md) | Corrections and rejections surface through the ordinary subscription path, with an explicit rollback |
| [ADR-0013](docs/design/decisions/ADR-0013-schema-version-and-versioned-command-names.md) | Every envelope declares the client schema version; command names carry a version suffix |
| [ADR-0014](docs/design/decisions/ADR-0014-command-determinism-is-a-non-goal.md) | Command determinism between client and server runs is an explicit non-goal |
| [ADR-0015](docs/design/decisions/ADR-0015-membership-revocation-developer-invoked-reset.md) | On membership revocation hoyadb exposes a reset operation, it does not purge on its own |
| [ADR-0016](docs/design/decisions/ADR-0016-durable-offline-queue.md) | Offline writes go through a durable, state-tracked, locally-persisted queue |
| [ADR-0017](docs/design/decisions/ADR-0017-server-side-tie-break.md) | Identical-timestamp conflicts are broken server-side — first received wins |
| [ADR-0018](docs/design/decisions/ADR-0018-multi-device-is-an-ordinary-conflict.md) | Two devices under one identity are an ordinary conflict case, not a special one |
| [ADR-0019](docs/design/decisions/ADR-0019-security-standards-scope.md) | Transport and auth standards are out of hoyadb's scope; at-rest encryption is engine-native |
| [ADR-0020](docs/design/decisions/ADR-0020-developer-supplied-encryption-key.md) | The developer supplies at-rest key material; hoyadb never generates, stores or manages it |
| [ADR-0021](docs/design/decisions/ADR-0021-local-only-logging-no-telemetry.md) | Command and trusted-context contents stay in local state; hoyadb sends no telemetry |
| [ADR-0022](docs/design/decisions/ADR-0022-performance-baseline-then-hold.md) | Performance — establish a baseline once there is an implementation, then hold or improve it |
| [ADR-0023](docs/design/decisions/ADR-0023-semver-and-reserved-namespace.md) | hoyadb's public API follows semver; its own bookkeeping uses a reserved namespace |
| [ADR-0024](docs/design/decisions/ADR-0024-durability-and-footprint-scope.md) | No durability guarantees beyond the queue's; hoyadb targets a small, mobile-appropriate dataset |
| [ADR-0025](docs/design/decisions/ADR-0025-async-serialized-handler-execution.md) | Command handlers are async and may read locally; hoyadb serializes them and commits each atomically |
| [ADR-0026](docs/design/decisions/ADR-0026-batching-is-the-default.md) | The reference transport always sends an array; each write resolves independently |
| [ADR-0027](docs/design/decisions/ADR-0027-minimal-query-model.md) | Query model — a deliberately minimal operator catalogue; indexing left undecided |
| [ADR-0028](docs/design/decisions/ADR-0028-per-command-observability.md) | Observability — per-command status, manual cancel, backoff with jitter, backend-owned key retention |
| [ADR-0029](docs/design/decisions/ADR-0029-documentation-artifact-root.md) | Keep formal artifacts under docs/design |
| [ADR-0030](docs/design/decisions/ADR-0030-engine-owned-storage-indexes.md) | Engines own physical indexes behind the portable storage query contract |
| [ADR-0031](docs/design/decisions/ADR-0031-schema-lifecycle.md) | Explicit relations and atomic managed schema lifecycle |
| [ADR-0032](docs/design/decisions/ADR-0032-command-sync-recovery.md) | Host-driven command scopes and durable guarded recovery |
| [ADR-0033](docs/design/decisions/ADR-0033-entity-sync-recovery.md) | Correlated entity diffs atomic paged pull and explicit recovery reset |
| [ADR-0034](docs/design/decisions/ADR-0034-protected-engines-and-diagnostics.md) | Supplied-key SQLCipher storage and bounded security diagnostics |
| [ADR-0035](docs/design/decisions/ADR-0035-general-sdk-and-restricted-mobile-builds.md) | General SDK bindings and explicitly approved restricted mobile builds |
| [ADR-0036](docs/design/decisions/ADR-0036-near-total-code-coverage.md) | Require code coverage close to 100 percent with justified gaps |
| [ADR-0037](docs/design/decisions/ADR-0037-per-database-command-serialization.md) | Serialize handlers per database while independent databases progress |
| [ADR-0038](docs/design/decisions/ADR-0038-stable-entity-metadata-identities.md) | Use stable metadata identities for new entity ledgers with explicit offline conversion |
| [ADR-0039](docs/design/decisions/ADR-0039-security-fixed-release-dependencies.md) | Select security-fixed engine/build dependencies while retaining format-4 compatibility and reviewed native gates |

- 2026-11-26 — The operator requested Monstera-inspired documentation design.
  SPEC-0041/UX-0003 and TOK-0001 adapt botanical greens, pale panels, rounded
  reading cards and a prominent getting-started path using original CSS and
  system fonts. The shared sidebar identifies its current page; the search
  border now meets the measured 3:1 threshold. Existing offline search, source
  evidence and unreleased labels remain. No dependency, library API, storage
  change or publication is part of this visual refresh.


- 2026-11-26 — After reviewing logo concepts, the operator selected the mint–cyan
  gradient identity and authorized its documentation application. This supersedes
  the earlier pale botanical presentation: TOK-0001 now defines dark reading
  surfaces, solid mint links, compact corners and a restricted identity gradient.
  CMP-0001 uses a local SVG h/leaf/database mark and favicon; CMP-0004 uses dark
  text on the primary gradient. Offline assets, source evidence and unreleased
  labels remain. Print uses dark text on white. No library, dependency or
  publication change is included.

- 2026-12-01 — The operator reported that Pages did not show the approved
  mint–cyan identity. Ship the prepared SVG, shared styles, shell, tokens and
  design regressions together (DEF-0079); verify the live source and asset
  hashes after the existing execution and browser gates. Preserve the selected
  visual direction and the local unused concept/avatar files.

- 2026-12-01 — Pin the Pages AVD generator to command-line tools 23.0 and
  validate owned target metadata before emulator launch (DEF-0075). The runner's
  12.0 generator wrote `android-0` for the API37.0 image; the emulator selected
  graphics API3 and disabled Vulkan. Two fresh 23.0-generated AVDs passed the
  unchanged hosted boot checks. Keep the image, GPU, memory, budgets, runtime
  facts and full Pages gates; these controls do not establish guide execution.

- 2026-12-02 — Resolve the installed application entry point in the packed
  browser fixture's import map (DEF-0080). Add a real-Chrome module-loading
  regression to documentation verification, with its source/fixture hashes and
  separate test-controls build recorded. Keep full conformance and publication
  gates; Node resolution alone does not establish browser module loading.

- 2026-12-02 — Admit the packed browser's owned HTTP endpoint and loaded page
  before module checks (DEF-0080). A controlled delayed-server case reproduces
  connection refusal and the misleading unresolved testing specifier. Share the
  original startup budget, retain all imports/export assertions and cleanup,
  and require a fresh hosted Pages result.

- 2026-12-02 — Preserve the existing four-ABI Android consumer configuration
  (DEF-0081). Extend the hosted release recipe's explicit selection to all four
  implemented builder targets, matching ARM32's distinct Rust/NDK names. Retain
  source, export, ELF, notice and historical comparison guards. The manual
  packager default and retained baselines stay unchanged. Fixture command checks
  are not native compilation or 32-bit runtime evidence.

- 2026-12-02 — Capture bounded packed-browser startup stages and HTTP admission
  outcomes after a fresh hosted readiness failure (DEF-0080). Preserve the shared
  deadline, controlled delay, loaded-page/module assertions and owned cleanup.
  Record option-name presence without values; exclude response bodies and error
  messages. Loopback diagnostics are not a hosted-cause finding or a passing
  Pages result.

- 2026-12-02 — Require the release candidate's exact AAR to pass the existing
  independent Kotlin SDK APK on the owned hosted x86_64/API37/16KiB emulator.
  Bind run/source/payload identity before and after execution, preserve all
  SDK assertions and operational limits, require restart and owned cleanup,
  and keep promotion dependent on the whole candidate's success. Reuse the
  documentation runner's explicit port validation while preserving local 5588.
  This adds a repeatable Kotlin SDK gate; it does not certify RN/Hermes or
  physical devices, or turn the retained local failures into passes.

- 2026-12-02 — Observe the unresolved packed-browser server/request path after
  hosted timing showed the controlled delay ending before the unchanged
  admission deadline (DEF-0080). Add one owned Python stack dump and an
  independent bounded HTTP probe after failed admission. Run the same fixture
  in a main-only hosted diagnostic workflow with source/input binding and no
  deployment/publication role. Preserve failures and all full release/Pages
  gates; diagnostic evidence alone does not establish the hosted cause.

- 2026-12-02 — Refresh Ubuntu package indexes before installing the existing
  emulator dependency in candidate and Pages jobs. The candidate's native build
  passed, but its SDK job failed an archive download with HTTP404 before tests.
  Execute both workflow prefixes against a stale-index fixture and require
  update failures to stop installation. Keep the failed attempt and all SDK
  limits/assertions; local fixture success is not hosted/runtime acceptance.

- 2026-12-02 — Initialize the owned emulator's log parent in its shared launcher
  after AVD validation. The candidate SDK route does not run the guide builder;
  its second hosted attempt failed before launch because that directory was
  absent. A clean-tree regression reproduces the exact failure and preserves
  earlier guide evidence. Keep all existing boot limits, device facts, SDK
  cases and owned cleanup; setup proof is not runtime acceptance.

- 2026-12-02 — Apply the four reviewed Actions updates together, including the
  local native-tools setup-node pin. Preserve Pages' generated `.nojekyll` in
  the new uploader with an explicit hidden-file input and a failing-then-passing
  regression. Keep archived artifact compatibility, digest-mismatch rejection,
  project tool versions, disabled caches, permissions and publishing gates.

- 2026-12-02 — Coordinate zeroize 1.9.2 across all four exact manifests, seven
  standalone locks and maintained notice/dependency indexes. Partial bot updates
  reproduced resolution and notice-digest failures. Verify the official archive
  and unchanged license bytes, preserve historical provider/build evidence, and
  rebuild final artifacts. Keep RN 0.88, Okio and isolated WASM upgrades separate
  until their own compatibility and runtime-graph acceptance is complete.

- 2026-12-02 — Bind the owned packed-browser HTTP fixture without reverse DNS.
  Hosted diagnostics identified `getfqdn` stalling during server construction,
  before the listening marker. Preserve numeric loopback binding and server
  metadata through the existing TCP bind, with a real subprocess regression
  that rejects hostname lookups and verifies static GET/business POST. Keep
  handler semantics, watchdog, admission deadlines, controlled delay and owned
  cleanup unchanged; local proof still requires fresh hosted Pages verification.

- 2026-12-02 — Record TC-0038 SR-23's fresh pinned-JDK observations before
  collector design. Preserve unsupported initial attempts, exactly narrowed
  retries, independent recording/PID checks and local raw evidence identities.
  The isolated child home and parent environment equality follow the existing
  procedure. Native lifetime completeness, compiler activation and ordinary
  packed RN runtime acceptance remain open; the observations change no release
  criterion.

- 2026-12-02 — Normalize supplied SR-23 evidence through a pure offline reader
  (SPEC-0034 / TC-0038 SR-24). Check headers, counts, PID consistency and positive
  controls without executing a decoder or treating consistency as provenance.
  Keep native completeness, compiling settings and source linkage unresolved.
  Exercise all pure security controls in the required GitHub design job with
  isolated normal and optimized Python; preserve every existing release gate.

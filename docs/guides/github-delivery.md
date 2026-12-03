# GitHub delivery

Scope: SPEC-0050 / TC-0054 and SPEC-0052 / TC-0056. Destination:
`hoyadb/hoyadb`. Workflow definitions do not prove hosted execution, registry
permissions or mobile runtime acceptance. Packages remain unpublished.

## Implementation

[CI](../../.github/workflows/ci.yml) runs on PRs, main, version tags, merge queues
and manual requests. It retains the GitLab verification commands, fetches locked
graphs before offline execution, builds ordinary WASM before JavaScript tests,
and validates installed client/testing tarballs. `Required checks` succeeds only
when every prerequisite job succeeds. Coverage and mutation gates are unchanged.
PR jobs have read-only repository access, no secrets and no submodules.

[Registry credentials](../../.github/workflows/registry-check.yml) can be
dispatched from main before any tag or candidate exists. Its protected `npm`
and `maven-central` jobs request the existing environment review, then check
bootstrap npm token identity, Central authentication and the configured GPG
identity using task-owned probe text. No package is uploaded or published.
The Central check distinguishes anonymous denial from an authenticated
not-found response; this proves token acceptance, not namespace publication
permission. `npm whoami` likewise does not prove package creation permission.
Run this check before creating an immutable release tag.

[Release candidate](../../.github/workflows/release-candidate.yml) is dispatched
from main with a planned version such as `v0.1.0`. It runs CI and builds Apple,
Android, Maven and RN artifacts from that exact commit, without creating a tag
or publishing. The native job uses **GitHub-hosted `macos-26-intel`** and the
[native tool setup](../../.github/actions/native-tools/action.yml). A dedicated
self-hosted Mac is no longer required by these workflow definitions.

After the native artifact upload, the `android-sdk` job runs on Ubuntu 24.04.
It consumes that same run's candidate, verifies its source and artifact inventory,
and builds the [independent Kotlin consumer](../../bindings/android/consumer/README.md)
against the exact Maven AAR. It requires actual x86_64/API37/16KiB execution,
all SDK cases, a separate restart process and owned-app cleanup. Any failure
fails the candidate run, so promotion's existing successful-run requirement
rejects it. The job retains consumer/build evidence for 14 days;
raw emulator logs and signing material are excluded. This does not establish
RN/Hermes, ordinary Gradle or physical/arm64 runtime acceptance.

This SDK route starts from a clean checkout without the guide builder's output.
The shared owned-emulator launcher creates its log directory after AVD metadata
validation. A clean-tree fixture reproduces the formerly missing-parent failure;
its passing setup check does not establish emulator boot or SDK execution.

The separate [RN iOS hosted tool observation](../../.github/workflows/rn-ios-hosted-tools.yml)
can run on the review branch before that workflow exists on main. Its
[inert reader](../../tools/ci/rn_ios_host.py) obtains the pinned official Ruby
3.4.9 archive as data, and reads only the four named GMP, libyaml and OpenSSL
imports plus their selected Homebrew receipt/formula and OS/Xcode/SDK metadata.
Provider imports may match the exact canonical targets of those four fixed
aliases. Unknown imports retain only counts and hashes in shared evidence.
The [helper reader](../../tools/ci/rn_ios_host_tools.py) also hashes the fixed
OS/Xcode helpers used by the reviewed recipes, and compares simulator wrapper
metadata without executing first-launch setup.
It neither extracts nor activates Ruby, CocoaPods, packages, compilers or devices.
The two named uploaded JSON records contain hashes, fixed labels and validated
public source/version/license metadata; raw local paths and complete metadata
remain job-local.
Unknown providers or malformed metadata cannot become approval. This observation
does not establish RN acceptance or replace any activation/runtime gate.
The candidate remains run `47016492367`, source
`874dce5c265363d1dcd8b9088d12209fc292b153`; the observation records its separate
harness commit. Merging harness changes before candidate promotion requires a
fresh candidate under the ordinary source-inventory rules.

If the hosted simulator component version differs from the selected Xcode
wrapper, the manual `provision_selected_xcode` input enables the separate
[setup helper](../../tools/ci/rn_ios_xcode_setup.py). It defaults off on every
push. Following [Apple's documented setup](https://developer.apple.com/documentation/xcode/downloading-and-installing-additional-xcode-components),
the helper runs only the pinned Xcode 26.5 `xcodebuild -runFirstLaunch` on a fresh
GitHub-hosted Intel runner. Its isolated privileged supervisor owns the fixed
installer child and bounds execution and cleanup. It preserves HOME and adds no
component-download or policy-change command. The named sanitized setup record
retains completion, cleanup and tool identities; raw context and output stay
job-local. Post-setup readers still run after a setup failure. A version match
or successful setup grants no library or app-runtime acceptance.

The same workflow has a separate manual `accept_candidate` input, also off by
default. It checks out the harness and candidate separately, verifies the two
fixed candidate artifact IDs and raw ZIP digests with the
[artifact reader](../../tools/ci/rn_ios_artifacts.py), then runs the
[ordinary consumer recipe](../../tools/ci/rn_ios_run.py). The reviewed expected
tool record is a retained independent observation; the current job cannot
replace it with its own observations. Explicit setup and the existing simulator
compatibility check are required before candidate acquisition or app execution.
The retained observation records wrapper `1051.54` and installed component
`1051.55`; the earlier strict version-match attempts remain failed evidence.
On 2026-12-03 the user authorized a compatibility test for this exact pair and
its reviewed wrapper, metadata, simctl and xcodebuild byte identities. The
separate `compatibility-test-authorized` disposition preserves
`installed_version_matches_wrapper=false`. It requires the independently pinned
authorization record, fresh successful selected first-launch worker and cleanup,
and unchanged pre/post source, provider and tool facts. Another pair or changed
identity still rejects. This authorizes testing, not runtime acceptance: all 51
groups, process restart, packed identities and owned cleanup remain required,
and the runtime profile still denies implicit wrapper-triggered xcodebuild setup.
Only the named sanitized `acceptance.json` is uploaded; raw reports, maps,
environment and child logs stay job-local. A preparation failure remains a failed
job and retains an explicit incomplete receipt.
The receipt identifies a fixed failing recipe stage and numeric HTTP status
when available, without sharing exception text, URLs, headers or response bodies.
Before artifact upload, the always-retainer also prints a fixed-prefix scalar
summary of that known stage/status and up to three fixed container-phase records.
Only bounded PID/exit values, strict cleanup/source/environment booleans and
allowlisted error types are shared; unknown facts remain null/unknown. This
console fallback survives artifact-service failure without printing the receipt,
graph, raw logs, local reports, arguments or environment values. Missing preparation
evidence stays incomplete and does not become an acceptance result.
A failed Xcode phase also retains two bounded, re-sanitized stream records before
the phase gate rejects. Each shares only a stable full-file size/SHA256, scanned
byte count, truncation status, fixed diagnostic-family/component matches and up
to four numeric Cocoa/POSIX codes per domain. Scan at most one MiB per stream;
matches describe that prefix, not a proven cause. Unreadable, changed or malformed
facts stay unknown. The console fallback prints the same fixed scalar records;
raw messages, lines, paths, URLs and arbitrary error-type text stay job-local.
Fixed process-launch and manifest compilation/evaluation labels, plus exact
helper path or basename tokens, distinguish observed failure signatures without
printing their commands. Helper mentions do not prove execution or a cause and
grant no permission; `sandbox-exec` remains listed while `xcrun` remains unlisted.
This changes no command, cache boundary, environment, budget or acceptance gate.
The three fixed native containers use the reviewed system curl through the
existing owned-process supervisor, with `-q` first, an empty task-owned CURL_HOME,
unchanged HOME, no inherited proxy/configuration settings and default TLS and
User-Agent behavior. HTTPS-only acquisition has finite connection/operation
limits and an exact size limit. Each partial file must match its unchanged size,
SHA256 and SHA512 before becoming a read-only input; failures remove the partial
file. Source, tools and providers are checked around acquisition. On 2026-12-03,
Python GET returned 403 while ordinary curl reached 200 on the same first fixed
container; the server's reason remains unknown. Earlier failed runs remain
failed evidence. No acquisition result establishes platform acceptance.

The separate manual [tiny Xcode diagnostic](../../.github/workflows/rn-ios-xcode-diagnostic.yml)
defaults off and requires explicit fresh selected-Xcode setup. On the review
branch, dispatch the registered `rn-ios-hosted-tools.yml` with
`accept_candidate=false`, `run_xcode_diagnostic=true` and
`provision_selected_xcode=true`. Its separate guarded job calls the local
reusable diagnostic at the same commit, retaining the caller's manual event,
branch and SHA. The new selector skips ordinary observation on this diagnostic
route; its false default preserves the existing ordinary jobs. Direct dispatch
of the branch-only diagnostic returned HTTP 404 before it was on the default
branch; this route requires no default-branch merge or candidate change. Its
[runner](../../tools/ci/rn_ios_xcode_probe.py) runs a build of one tracked
first-party Swift app and local Swift package for a generic Intel simulator,
with a 300-second limit and two workers. It acquires no npm, Ruby, gem, Pod or native-container inputs and launches
no simulator. It reuses the ordinary recipe's exact selected tool/metadata/provider
checks, the authorized 1051.54/1051.55 compatibility test, unchanged HOME, cache
boundary, network denial, owned process supervisor and finite cleanup. Project,
build, result, package and module-cache outputs are task-owned. No configuration,
security or repository directory receives a new write grant.

Only a re-sanitized `diagnostic.json` and fixed scalar console rows are
shared. In addition to the existing bounded Xcode stream facts, strict booleans
identify absolute-path mentions of SwiftPM user configuration, security, cache
and repository locations, plus exact `.swiftpm` and `Library/org.swift.swiftpm`
root-directory tokens. Their [primary path and process declarations](../../tools/ci/rn_ios_xcode_probe/swiftpm-path-sources.json)
are bound to exact public SwiftPM source files; this does not establish that
Xcode's embedded implementation equals that revision. Matches describe the
scanned log prefix; they prove neither a cause nor an access attempt. Unknown or
changed logs stay unknown. This isolates a small local-package build following
the permission/package-resolution labels in run 47067345441; it does not assert
reproduction of the ordinary consumer failure. Diagnostic completion establishes
no RN runtime, candidate, release or publication acceptance. Earlier failures and
all ordinary acceptance gates remain in force.
The same diagnostic reads only the fixed canonical regular `/usr/bin/xcrun`
before and after the operation, bounded to 16 MiB per read. It shares only size,
SHA256, a strict equality flag and an allowlisted error type; aliases, missing,
changed or malformed identities stay unknown. These data reads neither execute
the helper nor add it to the reviewed tool table or executable policy. The
three summary/stream console rows carry the same re-sanitized scalar facts. Installed
Apple-tool provenance retains the hosted boundary, without a source-equivalence
claim or a new acceptance gate.

The short diagnostic also retains [typed line facts](../../tools/ci/rn_ios_xcode_payload.py)
from the same verified one-MiB stream prefix: at most 32 nonempty lines per
stream and 2,048 scanned bytes per line. Each record contains only line identity,
counts, explicit error-domain/code facts and fixed operation-word, reason,
component/suffix and configured-root role labels. Unknown words and paths never
leave the job; only their counts or an `other-absolute`/`ambiguous-path` label
remain. Permission wording and a known role on one line are recorded as a
relation, not a cause or proof of a denied syscall. Words are mentions, not an
inferred execution sequence. URLs, paths and private fragments never become
operation terms. The three summary/stream rows remain, plus at most 64 typed
scalar line rows; malformed records and changed/unreadable logs stay unknown.
This adds no subprocess, log-derived filesystem access, permission, cache or
HOME change and grants no helper execution. It does not assert that a public
SwiftPM revision equals Xcode's embedded implementation.

Both Xcode child plans select `SWIFTPM_MODULECACHE_OVERRIDE` as the existing
owned `swift` cache directory. The pinned public `ManifestLoader.swift` reads
this environment value, passes it as `-module-cache-path`, and includes it in
the compiled manifest's inner sandbox writable directories. App build settings
alone do not select this manifest-loader environment value. The plans copy the
minimal child environment and replace a supplied override; HOME and the caller's
environment stay unchanged. No write root or helper is added, and Pod, Metro,
Hermes and runtime environments are unaffected. This is a source-backed cache
routing hypothesis following the observed `.swiftmodule` open denials in short
run 47086762205; the denied absolute path and embedded source equivalence remain
unknown. Require a successful short hosted build before retrying ordinary RN
acceptance, and retain every original acceptance gate.

The release AAR explicitly selects the four existing Android builder ABIs:
`x86_64`, `arm64-v8a`, `armeabi-v7a` and `x86`. This preserves the existing
consumer's four-ABI configuration. Each slice retains provider/source, export,
ELF and notice validation. Historical binary comparisons still cover only their
two retained 64-bit baselines. Additional slices are build-only until their
independent runtime checks pass; packaging does not establish device support.

The setup selects Xcode 26.5 (17F42) and JDK 17, installs SDK 37.0/build-tools 37.0.0,
NDK 27.1.12297006 and pinned Rust targets, and obtains LLVM 22.1.8 tools from
Rust 1.98.1's checksum-verified `llvm-tools` component. WASM C compilation
selects the hosted image's LLVM 20.1.8 explicitly, as the Linux lane already uses
its WASM-capable clang rather than Apple's clang. It installs the official
Kotlin 2.4.21 compiler ZIP only after checking its archive hash and reviewed
launcher/compiler closure. Runtime JARs and POMs retain their reviewed hashes.
Node 22.23.5, npm 11.21.3 and Python 3.14.10 replace the older CI versions.
TypeScript remains 7.0.2; wasm-bindgen remains 0.2.129.
The official ripgrep 16.0.0 Intel macOS binary is downloaded with a pinned
SHA256 and added to PATH. It is required by the ordinary WASM artifact guard;
its absence fails the build rather than skipping the inspection.
The Kotlin guide retains language/API 2.1 and Java 8 bytecode. Its strict
compiler flags suppress only version diagnostics for this intentionally older
compatibility profile. Provisioning executes two compiler probes: ordinary
code must compile to Java 8, and a source deprecation must still fail with
`-Werror`. The SDK runtime and language/API floor are unchanged.

The Xcode 26.3 hosted candidate failed the unchanged two-package-manager module
import check; the same check passes locally with Xcode 26.5. The selected
[Intel macOS 26 image](https://github.com/actions/runner-images/blob/main/images/macos/macos-26-Readme.md)
supplies that version. No check is suppressed, and a fresh hosted build must
confirm this profile. Mixed-manager compatibility with Xcode 26.3 is not
established by these results (DEF-0076).

Upstream notes reviewed: [Xcode 26.5](https://developer.apple.com/documentation/xcode-release-notes/xcode-26_5-release-notes),
[Clang 20.1](https://releases.llvm.org/20.1.0/tools/clang/docs/ReleaseNotes.html),
[LLVM 20.1](https://releases.llvm.org/20.1.0/docs/ReleaseNotes.html) and the
[20.1.8 patch release](https://github.com/llvm/llvm-project/releases/tag/llvmorg-20.1.8).
Xcode needs macOS 26.2 or newer. LLVM 20 changes generic WASM CPU defaults,
including bulk-memory operations; fresh packed-consumer and browser checks
remain required for artifacts produced with this profile.

Explicit roots (`ANDROID_SDK_ROOT`, `JAVA_HOME`, `HOYADB_KOTLIN_HOME`,
`HOYADB_KOTLIN_RUNTIME_DIR`, `HOYADB_RUST_SYSROOT`, `HOYADB_NATIVE_NM`) replace
workstation paths. Relocation never accepts different compiler/runtime/link-input
bytes. Java injection, source drift, provider, notice, export, ELF alignment,
ABI and package-content checks remain failures. JNI outputs use the fresh
release-owned directory, passed to the AAR verifier with `--jni-root`; existing
local JNI artifacts are preserved.

The [native recipe](../../tools/ci/native.sh) retains Swift tests and API checks,
reviewed Android provider/JNI/class builds, final AAR certification and RN tarball
inspection. Fresh Apple provider review inspects every library architecture,
checks approved OS crypto imports and rejects LibTomCrypt. It creates a separate
generated corpus, records inspector/command/output hashes, and binds its notice
index to the trusted compilation parent. Old evidence is never refreshed by
merely copying new library hashes.

A successful candidate artifact contains `Package.swift`,
`release-candidate.json` and `candidate.json`. The generated root Swift manifest
points to the immutable versioned GitHub release ZIP and uses **that exact ZIP's
SHA256**. Copy its first two files to repository `Package.swift` and
`.github/release-candidate.json`, review and commit them, then create the version
tag. Changing any other tracked source requires a new candidate.

[Release](../../.github/workflows/release.yml) is then dispatched from main with
that existing strict tag and the successful candidate workflow run ID. Preflight
checks tag ancestry, package metadata, the candidate run's repository/workflow/
branch/event/success, exact artifact inventory, unchanged source inventory and
the generated Swift manifest. It reruns CI on the tag. Promotion downloads the
original candidate artifacts; it never rebuilds a different Apple ZIP behind
an already reviewed checksum. Start with `publish: false` to verify promotion;
it calls the same protected credential workflow using the checked tagged source.
Named secrets are passed explicitly and the called jobs select their protected
environments. Real candidate validation/publication remains separate.

With `publish: true`, main-restricted environments govern Central, GitHub
Releases and npm. Signing requires the primary fingerprint
`4F3C1E0A0E7B85E827CADC64944BED2E944562B7`; an unexpected imported key rejects.
A disposable keyring signs and locally verifies every detached signature before
Central upload. Key/passphrase values are never command arguments or artifacts.
Central receives POM metadata, sources, usage documentation, notices, signatures
and checksums. Downstream publication waits for Central's `PUBLISHED` state.
GitHub Releases receives the candidate Apple ZIP and build evidence; npm receives
the checked client, testing and RN tarballs in dependency order with provenance.
Publication across registries is not atomic. Inspect partial results before a
retry; never overwrite or silently skip an already published version.

[Documentation](../../.github/workflows/pages.yml) runs only on main. A trusted
Ubuntu KVM job builds and executes the real Kotlin guide on the task-owned
x86_64 API37/16KiB emulator. The Intel Mac job depends on that success and admits
only its same-workflow-run artifact: current commit/helper, source/artifact/log
hashes, owned-device facts, zero exit and completion marker must match. The
export contains only verified inputs/artifacts and the guide log; raw emulator
logs are excluded. Its report records the actual Android execution command and
origin separately from the macOS evidence-admission command.

The Mac then runs the full remaining documentation verification, Swift/C
execution, site/reference build, real Chrome inspection and report-bundling
rebuild before uploading `docs/public/dist`. Deploy sends only that verified
artifact to Pages. Ordinary local `verify.py` still builds/runs Kotlin;
`--kotlin-evidence` explicitly selects the checked artifact route used by CI.
The configured custom domain is `https://www.hoyadb.dev/` (with the project
URL `https://hoyadb.github.io/hoyadb/`). DNS and GitHub's approved certificate
were checked on 2026-11-30; HTTPS enforcement is enabled. Verify the current
workflow result and live URL before declaring deployment successful. Every
native example and browser check remains required.
Browser application acceptance uses a fresh task-owned checkout view without
prior output directories, then retains its real result at the usual report path
(DEF-0077). The regression runner is included in verification source hashes.

Before expensive documentation builds, a five-minute owned-emulator health
probe first requires successful emulator version and acceleration checks.
Pages installs and selects Android command-line tools 23.0 before generating
the AVD and records that generator's metadata. The preinstalled 12.0 generator
wrote `target=android-0` for the dotted API37.0 image; the emulator then selected
graphics API3 and disabled Vulkan. The runner now rejects a missing, duplicate
or mismatched sibling `.ini` target or a conflicting `config.ini` target before
launching its owned process. Valid metadata matches `android-37.0`; no metadata
is repaired automatically. The image, renderer and boot budgets are unchanged.
KVM permission checks wait for the triggered udev events to settle.
The Ubuntu job installs [`libpulse0`](https://packages.ubuntu.com/noble/amd64/libpulse0/filelist)
after refreshing its package indexes. The candidate SDK job uses the same order;
an index-refresh failure stops provisioning. Candidate 46928583410 failed an
archive download with HTTP404 before SDK execution; the ordering regression
models a stale host index, while actual hosted provisioning still needs a pass.
This dependency supplies `libpulse.so.0`, which was absent in hosted
run 46565258559. A failed tool check stops before device startup; adding this
prerequisite is not proof that the later guest-boot stall is resolved. The
probe checks x86_64/API37/16KiB boot on console port 5584 (ADB port 5585, within
default discovery). Installed emulator/image metadata and bounded startup head
and tail context help distinguish host setup from guest boot failures. Partial
boundary lines are discarded before authentication redaction.
The helper explicitly requests 4096MB for API37, matching Google's
[documented minimum](https://developer.android.com/studio/releases/emulator).
CI records selected generated AVD settings; failure diagnostics extract only
numeric guest kernel memory from a bounded scan. This records actual allocation
without inventing a threshold for memory remaining after kernel reservations.
`HOYADB_EMULATOR_PORT` selects this explicit CI port; an unset variable preserves
the existing local default. Boot health creates no
guide execution evidence. Actual guide execution retains its separate
900-second boot budget. Startup failures retain `emulator-diagnostics.txt` and
`emulator-startup-sample.txt` for seven days. The latter preserves intervening
startup failures, with both input and UTF-8 output bounded to one MiB. Both use
complete lines and authentication redaction; raw logs and directory/glob uploads
are forbidden. The helper reaps only its launched process and leaves the shared
ADB server running.

Shutdown also retains its owned-process kill/reap fallback when ADB ownership or
console shutdown raises, while propagating that error (DEF-0078). This cleanup
guarantee does not identify or fix the intermittent guest restart loop.

For startup investigation, manually dispatch `pages.yml` with `observe_boot=true`.
It defaults off and runs only after a failure. The separate fresh boot may take
up to the existing 900-second guide budget, reports elapsed time and actual
API37/16KiB facts, then stops its owned process. It creates no guide evidence;
the failed job still blocks the site and deployment. Numeric effective hardware
and guest service counts describe only the first MiB of owned startup output.
An unobserved event is not proof that it never occurred outside that sample.

## Rules

External actions are SHA-pinned and tracked by Dependabot. Native and Pages jobs
run only from trusted main, without publishing secrets. Publication environments
require review and disallow administrator bypass. Candidate archives are retained
for 14 days; if they expire, build and review a new candidate.

Reviewed updates use [download-artifact 8.0.2](https://github.com/actions/download-artifact/releases/tag/v8.0.2),
[upload-pages-artifact 5.0.0](https://github.com/actions/upload-pages-artifact/releases/tag/v5.0.0),
[setup-go 7.1.0](https://github.com/actions/setup-go/releases/tag/v7.1.0) and
[setup-node 7.1.0](https://github.com/actions/setup-node/releases/tag/v7.1.0).
The [download v8 transition](https://github.com/actions/download-artifact/releases/tag/v8.0.0)
makes digest mismatches fail; keep that default with the existing archived uploads.
Pages explicitly includes hidden files to preserve the generated `.nojekyll`
marker. [Setup-node v7](https://github.com/actions/setup-node/releases/tag/v7.0.0)
removes its dummy token; registry steps supply a real token or use OIDC, and
registry npm upgrades ignore generated authentication with `--userconfig /dev/null`.
Node 22.23.5 and disabled package caches remain unchanged. Review local composite
action pins too: the native-tools setup-node pin is updated with the workflows.

The first-release dependency review keeps these changes coordinated:

| Dependency | Current decision | Upstream notes |
| --- | --- | --- |
| zeroize 1.9.2 | Update all four exact manifests, seven locks and maintained notice indexes together; rebuild artifacts from that source. | [Optimized byte/slice wiping and fallback barrier](https://github.com/RustCrypto/utils/blob/zeroize-v1.9.2/zeroize/CHANGELOG.md). |
| React Native 0.88.1 | Defer the Maven-only PRs: current peers remain exactly RN 0.86.3/React 19.2.3. A framework upgrade needs matching React, Codegen, Gradle plugin and Hermes. | [0.88.1 release](https://github.com/react/react-native/releases/tag/v0.88.1). |
| Okio 3.18.2 | Defer until its selected runtime graph and archive/license/advisory delta are reviewed and exercised. The old strict pin is confirmed; an API reason for it was not found. | [Base64 compatibility fix](https://github.com/lysine-dev/okio/blob/main/CHANGELOG.md#version-3182). |
| Isolated WASM spike 0.2.130 | Defer until matching reviewed CLI/glue and actual browser cases are migrated; current spike instructions still name 0.2.104. | [0.2.130 release](https://github.com/wasm-bindgen/wasm-bindgen/releases/tag/0.2.130). |

The partial zeroize PRs failed split exact pins, stale standalone locks and
maintained notice hashes. The shared-pin regression now checks the coordinated
source inputs; it does not certify earlier binaries with the updated dependency.
Historical provider/build evidence remains unchanged. Deferred versions are
separate upgrades, not findings that those upstream releases are unsafe.

Native recipes do not establish ordinary RN application conformance. Execute
the exact packed candidate through the current iOS/Android activation consumers
before approving publication. The official RN Gradle included-build graph still
needs its own resolved dependency review and execution: changing the root Kotlin
plugin does not prove that every included build uses the fixed version. Existing
cache prohibitions remain in place. Physical/arm64 runtime support requires its
own evidence; built slices and environment approval do not supply that evidence.
See [activation](../../packages/react-native/ACTIVATION.md),
[Swift](../../bindings/swift/README.md) and [docs verification](../public/README.md).

## Repository and account setup

Checked during this release preparation on 2026-11-30–2026-12-01:

- Private vulnerability reporting is enabled; [SECURITY.md](../../SECURITY.md)
  links to the repository's private advisory form.
- `native-build`, `documentation-build`, `github-release`, `npm` and
  `maven-central` environments allow only main. The three publication
  environments require the configured maintainer's review.
- The user confirmed that Sonatype has verified `dev.hoyadb`.
- Environment secret names `NPM_TOKEN`, `CENTRAL_TOKEN`,
  `MAVEN_GPG_PRIVATE_KEY` and `MAVEN_GPG_PASSPHRASE` are present. Protected
  [registry check 46546886917](https://github.com/hoyadb/hoyadb/actions/runs/46546886917)
  passed npm identity, Central's authenticated protected lookup and disposable
  GPG signing/verification. Package creation and namespace publication permissions
  remain unverified until actual validation/publication.
- The public signing key was uploaded to Ubuntu's keyserver and downloaded
  again with the matching full fingerprint. The protected registry check also
  imported the stored private key and verified its disposable signature.

Require `Required checks` on main and protect `v*` tags from changes/deletion.
In Settings → Pages select **GitHub Actions**, with `github-pages` restricted to
main. Pages uses its scoped workflow token and needs no personal access token.
Check the actual settings and hosted runs before declaring delivery ready.

For npm's first publication, the `npm` environment's granular `NPM_TOKEN` must
allow package creation/publication for `@hoyadb`. Once packages exist, configure
a trusted publisher **on each package**: owner `hoyadb`, repository `hoyadb`,
workflow `release.yml`, environment `npm`; then remove the bootstrap token.
See [npm trusted publishing](https://docs.npmjs.com/trusted-publishers/).

Central's token is the Portal token username/password joined with `:` and base64
encoded, supplied as its Bearer token. Keep the armored private signing key and
passphrase in environment secrets. See the [Portal API](https://central.sonatype.org/publish/publish-portal-api/)
and [Central requirements](https://central.sonatype.org/publish/requirements/).
Never commit secret values. No additional Swift registry account or GPG key is
used by this GitHub Release/SwiftPM distribution path.

## Required checks

```sh
python3 -m unittest discover -s tools/ci -p 'test_*.py'
python3 -m unittest discover -s tests/packaging -p 'test_*.py'
python3 -m unittest discover -s tools/release -p 'test_*.py'
python3 -m unittest discover -s bindings/android/tools -p 'test_*.py'
python3 -m unittest discover -s crates/hoyadb-native/tools -p 'test_*.py'
python3 docs/public/check_kotlin_compiler.py
python3 tools/release/compatibility.py sources
python3 tools/ci/delivery.py release --tag v0.1.0 --repository hoyadb/hoyadb
actionlint
bash -n tools/ci/native.sh
python3 tools/traceability/trace_check.py docs/design
python3 tools/traceability/rtm_gen.py docs/design --check
```

Install actionlint with `go install github.com/rhysd/actionlint/cmd/actionlint@v1.7.12`.
Run normal contribution and package checks too. Local metadata checks do not
prove tags, installed consumers, registry permissions or hosted execution.

## Update this page when

Update workflow triggers, tool versions, permissions, runner requirements,
registry configuration, signing identity, candidate format or acceptance gates.
Preserve accepted ADR bodies and recorded historical evidence.

---
id: DEF-0080
title: Packed browser consumer cannot resolve the testing package application import
type: defect
status: draft
owner: contact@btk-consulting.fr
created: 2026-12-02
updated: 2026-12-02
parents: [SPEC-0033]
affects: [SPEC-0033, SPEC-0052]
regression_for: [TC-0036, TC-0056]
tags: [packaging, tooling, browser, regression]
---

# DEF-0080: Packed browser application import

## Observed failure

The ordinary `packed-consumer.mjs --serve` browser fixture remains at its
initial loading text. Real Chrome reports `Failed to resolve module specifier
"@hoyadb/client/application"` before the consumer starts. The generated import
map names the client, host and testing entry points, but the installed testing
package also imports the client's application entry point. The Node package
checks resolve that export normally and do not expose this browser-only omission.

This was reproduced using the exact npm tarballs from candidate workflow
46878883500 at source `5b534f4cdc3abaaae8f21b639e5365509a1fa8d6`.
It is a consumer-harness failure, not a passing full browser conformance result.

## Acceptance before correction

Add a real-browser regression using the actual served packed-consumer page and
its generated import map. Import the installed testing and application entry
points and check their public functions. First reproduce the missing application
specifier, then add only its installed-package mapping. Keep the existing
packed type/runtime assertions, ordinary WASM, separate test-controls artifact,
conformance cases and disposable browser/server cleanup.

Run the complete ordinary browser fixture, including the actual page reload,
protected authored migrations, wrong-key rejection and owned-file cleanup.
Retain failures as failures. No database/API/dependency or release-gate change.

## Verification

The focused real-Chrome regression first failed with the exact missing
application specifier, then passed with the mapping. It checks the actual
`createFakeTransport`, `encodeJson` and `decodeJson` exports. Source-hash
expectations independently failed before the new regression and its consumed
fixtures were recorded. Documentation verification now builds separate test
controls, runs the regression and binds its source and generated inputs.

The full ordinary browser fixture also passed all 37 reported cases using the
exact candidate npm tarballs, including its real page reload, protected authored
migrations, wrong-key failure and owned-file cleanup. This used the corrected
consumer harness; candidate 46878883500 itself retains the earlier source cut.
Fresh hosted verification and a new candidate remain required after the fix.

## Hosted startup follow-up — 2026-12-02

The fresh Pages run 46889312882 at `1e816c3` failed the new module-loading test
with an unresolved `@hoyadb/testing` specifier. This differs from the original
missing application mapping: the served page source includes both mappings.
The test navigates after a parent-process message printed before the Python
server is listening, then continues after its page-readiness loop even when
the required document was never observed. Server-startup timing is a hypothesis
until a controlled delayed-server regression reproduces the failure.

Acceptance for the follow-up: delay only the task-owned fixture server, retain
the actual packed page/imports/export assertions, and first reproduce the
failure. Require a serving endpoint before navigation and a successful loaded
document before importing modules. Keep existing time budgets and cleanup;
neither retry an arbitrary failed test nor weaken module/conformance checks.

The controlled case blocks the owned server until Chrome is attached, then
delays it by eight seconds. Before the correction it reproduced the unresolved
testing specifier and recorded `net::ERR_CONNECTION_REFUSED` from navigation.
With HTTP readiness inside the original shared 50-second server budget, the
same case passes successful navigation, loaded-document/import-map admission
and all original export assertions. The 120-second test limit and other existing
wait limits are unchanged; the browser profile and server group are cleaned.

The older hosted log did not record its navigation result, so the exact cause
of that hosted failure is not independently established by this reproduction.
The demonstrated startup race is corrected; a fresh hosted pass remains required.

## Hosted HTTP-admission diagnostics — 2026-12-02

Pages run 46900205556 at `bc48f84` failed the HTTP admission assertion after
about 50 seconds. Its parent printed the packed-consumer URL, but the log lacks
stage timing and the last probe result. This does not identify a delayed child,
incorrect response, transport failure or exhausted remaining startup budget.
The same unchanged local test passed in 15.9 seconds, with a serving response
observed at 15.7 seconds. Local success does not explain the hosted failure.

Extract the existing HTTP admission loop without changing its 50-second shared
deadline, request cap, polling interval, child-exit guard or import-map admission.
Add only bounded observations: elapsed parent/gate/Chrome stages, attempt count,
last probe, latest completed HTTP response and first error, with bounded status,
checked import-map Boolean or error name/code, Python path shape and
the presence of specific proxy/Python option names. No option values, response
bodies or arbitrary error messages enter those observations. Keep the eight-
second controlled delay, navigation/module assertions and owned cleanup intact.

Real loopback regressions first failed because the prior admission logic omitted
response and connection-failure facts. They then passed non-success response,
wrong page, delayed success and refused-connection cases, plus child-failure,
expired-deadline, non-Error and capped-error controls. A deadline abort does not
erase the latest response or first error; an uninspected body remains unknown.
The source-binding regression separately failed until the helper and its tests
were included. This is diagnostic coverage; the hosted
cause and a fresh Pages pass remain unresolved.

## Server-path observation — 2026-12-02

Pages run 46919604580 at `0068225` records the controlled delay finishing at
21.130 seconds and HTTP admission failing at 50.125 seconds after 185 probes.
No completed response was observed; the first error was `ECONNREFUSED` and the
last was `TimeoutError`. All recorded proxy/Python option-presence flags were
false. This rules out the controlled delay consuming the whole startup budget
in that run. It does not distinguish failure before headers from a stalled body
or identify the server/request-path cause.

Enable a one-shot Python traceback only for this owned diagnostic fixture,
15 seconds after Python starts. Record watchdog/listening stages. After failed
admission, make one independent Node HTTP observation with a one-second absolute
limit and 64KiB body cap. Retain connection, headers, byte count and checked
import-map facts without response bodies, arbitrary messages or environment
values. The traceback exposes filenames, function names and line numbers;
Python's bounded dump and the existing output cap may omit evidence. It does
not include source lines or local values and does not establish a cause itself.

Real fixture tests first rejected the absent diagnostic option, then proved
serving before and after the one-shot traceback without leaking response data.
Independent HTTP tests first failed without the observer, then covered complete,
headers-only, no-response, oversized and refused responses. The complete Chrome
module regression also passes locally. None changes original admission, delay,
deadline, module assertions or owned cleanup; observation cannot admit a failure.

A manual main-only workflow uses the same hosted Mac/native-tools profile,
binds the clean source and generated fixture inputs before and after execution,
and retains diagnostic artifacts even on failure. It has no publication or
deployment step. Its result is separate from full Pages verification and release
candidate promotion. The hosted cause and a fresh Pages pass remain open.

## Numeric loopback bind follow-up — 2026-12-02

The public log for [Documentation run 46964698007](https://github.com/hoyadb/hoyadb/actions/runs/46964698007/job/143766757824)
at `97db4a9` records the one-shot traceback inside Python's `socket.getfqdn`, called by
`HTTPServer.server_bind` during `ThreadingHTTPServer` construction. The listening
marker never appears before the unchanged 50-second HTTP admission fails.
This establishes a hostname lookup stall before serving in that run; it does
not establish why the host resolver stalled or a full Pages pass.

Acceptance before correction: make hostname lookups fail in the actual fixture
subprocess and first reproduce startup failure. Then require an ephemeral
numeric `127.0.0.1` binding with populated `server_name`/`server_port`, an actual
static GET, and applied/rejected business POST responses with original reversed
correlations. Avoid DNS only in this owned fixture's bind path; preserve its
handler, watchdog, admission deadlines, controlled delay and cleanup.

The actual subprocess regression first failed at `HTTPServer.server_bind`'s
`socket.getfqdn` call with the deliberate lookup rejection. After the fixture
bind override, all five fixture tests pass, including numeric server metadata,
real static/business requests, original correlation ordering and serving both
before and after the one-shot watchdog. The handler and admission logic are
unchanged. A fresh hosted browser/Pages result remains required.

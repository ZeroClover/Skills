# Design

## Context

See proposal.md for the migration boundary. The current runner serializes catalog checks, tab creation, a one-second shell delay and agent startup. It already dispatches rounds concurrently, atomically replaces the manifest and validates reports independently of the transport. Reuse those mechanisms, not the layout model.

Local macOS probes with hc 0.1.22, Pi 1.12.0 and Antigravity 1.6.5 exercised the default four reviewers twice. Both backends delivered eight valid reports each. After a normal restart of a **test** Core, all four addresses, creation times and PIDs survived; turns advanced from 1 to 2 and reviewers recalled a first-round marker. Three warm four-way startup trials had medians of 0.98 s (hc) and 4.47 s (parallel Herdr with shell delay), excluding preflight and server setup. These are feasibility observations, not latency guarantees or a crash-recovery promise.

## Goals / Non-Goals

**Goals:** Keep the runner usable from inside or outside a managed terminal. Permit independent startups and safe recovery using only the run directory and the same local Core. Keep review policy separate from terminal state.

**Non-Goals:** No service supervisor, remote machines, automatic model substitution, cross-version run migration, detached process sweeper or new Python packages. One orchestrator writes a run at a time; status may observe it concurrently.

## Decisions

### 1. Use the installed hc CLI, not a second backend or socket client

Use argument arrays, explicit local targets, explicit --json for structured results and bounded subprocesses. Terminate options with -- before send/keys positionals. Remove HC_TERMINAL_ID from the runner's hc subprocess environment, not from reviewers; keep Core routing settings. Avoid relying on the caller terminal for wait affinity or reply routing.

Parse structured stderr on failure; treat malformed replies and CLI timeouts as uncertainty. Use visible-screen text only for diagnostics and the existing narrow trust flow. Record CLI and serving versions, warning on differences. Gate on the required options and response fields below, not version equality. Refuse incompatible shapes rather than guessing state or ownership. Keep commands and flags, including timeouts in their original units, converting to fractional hc seconds at the boundary (both wait and send --wait accepted 0.5 in a local probe) and bounding waits by the caller's deadline.

After the role guard, init records a backend discriminator, run ID and the local core.id from hc server status --json, not the server PID. This query itself auto-started a stopped test Core on macOS. No explicit lifecycle commands, including on cleanup. A missing binary, unusable endpoint or incompatible response is actionable failure.

Local list, version and collect do not query the Core. Skip unsupported runs in list; reject any explicitly selected legacy run, including for local commands, without changing it. Replace session fields in list/status with batch state and Core/terminal evidence. Do not expose another batch's command line or screen on mismatch.

### 2. Launch independent terminals and checkpoint each attempt

Keep reviewer validation, configuration immutability, custom cwd version comparisons and best-effort model catalogs. Run catalog checks through local hc exec in the configured directory to probe the Core's actual environment rather than the caller's PATH. Parse raw stdout with the existing catalog checks. Run independent preflight/start workers concurrently; serialize manifest changes and atomic saves with a run-local lock, not CLI waits.

Record each launch intent and requested argv before spawning, then checkpoint the outcome, including failures. Preserve logical names in reports and labels. Use a short unique launch name such as `mmr-` plus 16 random hex digits (within 32 characters), not a concatenation of full run and reviewer names. Record it for interrupted-launch discovery. A definitive name_taken fails that attempt; a subsequent start chooses a fresh name.

Launch an interactive program with this argument vector:

```text
hc run --bg --json --no-parent --no-notify --cwd … --name …
  --label run=… --label reviewer=… -- /usr/bin/env
  MMR_ROLE=reviewer MMR_RUN_ID=… <harness> <args>
```

This supplies per-process variables without modifying the Core environment or interpolating a shell command. Do not enable keep, automatic removal or parent waits: a replacement shell is not a reviewer, and exit evidence must remain inspectable. Require a nonempty executable name or path without a leading dash or equals sign. Use existing argument templates and explicit argument lists; for a codex basename ensure --no-daemon appears once in option position before positional arguments or --, even with custom args, as required by hc --skill. Preserve extra arguments and record the effective launch. Do not put credentials in arguments.

Persist the returned local address immediately. Get the terminal, compare it to launch intent and save created_ms, argv, cwd and labels before waiting. The launch summary can initially say env; use the observed full argv including the wrapper, not the foreground title (Pi rewrites it). Corroborate with status, foreground metadata and a screen excerpt.

Wait for positive interactive readiness via hc wait and get; live alone is insufficient. A missing status, error, early exit or timeout is not success. For a blocked startup, verify the terminal and inspect hc read --json --lines 0. Only answer a recognized trust prompt whose displayed directory and affirmative selection can be established for that configured cwd; log the keys, recheck readiness and leave ambiguity or any other question to the operator. Never force a send.

Bare wait can return the previous blocked state immediately. Before confirming, subscribe to hc events --json --terminal for the verified address. Recheck via get after keys, on notifications and at the deadline (events are hints, not authorization); require idle/done with the dialog gone. Stop the subscription on every exit. Never press twice on a stale blocked state. Resume message-interrupted startup waits within the original deadline.

### 3. Verify ownership per operation, not by session or name

Compare current core.id and `hc get <local address>` with the stored identity in the spec before any terminal action, including recovery, reading the screen and removal after kill. Reject nonlocal addresses even in discovery. Resolve the configured directory before launch and compare the recorded canonical launch path. Compare launch cwd rather than mutable foreground cwd. Record only the mismatch reason if ownership fails. Discovery with hc ls --all --label run=… is diagnostic only, never authority.

Definitive non-creation (invalid parameters, name taken, explicit spawn failure without allocation) permits a later start. A wrapper that exits with 127 has allocated a terminal: verify it normally. An ambiguous launch (interruption before full identity, lost response, registry save failure or spawn_pending) remains unresolved: surface the attempted name and candidate addresses, require manual reconciliation and do not retry or clean that target automatically. Recheck pending spawns on later status/start. For incomplete identity, a recorded address confirmed absent on the same Core after manual retirement clears the attempt. Without an address, an empty label search alone proves nothing: report incomplete cleanup, reconcile manually and use a new batch rather than adopting candidates.

For fully identified attempts, distinguish verified live, finished, confirmed not_found on the same Core, mismatch and query failure. Never conflate the last two with absence. Reuse healthy conversations; a retry may replace a confirmed lost reviewer or retire a verified failed startup, retaining prior attempt evidence and reporting lost context. Never replace an outstanding or uncertain live request automatically.

Cleanup walks all attempts, not just the latest successes. Kill verified live targets, verify finished records again before rm, accept confirmed absence, checkpoint each step and report leftovers even if other targets succeed. Preserve the shared Core, worktrees and evidence.

### 4. Keep delivery, waiting and report validity separate

Continue using short prompts pointing at a shared versioned brief. Reject duplicate reviewer selectors before starting workers. Check ownership and readiness for each send. Reject missing status. For an error state, report diagnostics and allow only an explicit targeted reprompt after inspection, never automatic dispatch. Record the exact attempt and prior turn with unknown delivery before invoking hc send --wait. Use a plain hc wait for continuation.

Never rely on --if idle for done: all four second sends with that condition returned status_mismatch with nothing typed. Use --if idle for idle. For done, recheck immediately before a normal send; do not queue working agents. One writer owns dispatch, including manual intervention. Inspect get's nested status.state separately from the flat wait status and send's nested wait result.

| Evidence | Interpretation without a valid report |
| --- | --- |
| working before send; blocked or status_mismatch refusal | Not sent; busy or inspect the dialog/state |
| Successful send response | Record submission turn and started; started describes activity, not delivery or completion |
| wait.reason timeout (even exit 0), message interruption, or not_started | Preserve submission; timeout, interrupted wait or stalled respectively; inspect before any explicit retry |
| CLI failure without definitive refusal or interrupted caller | Delivery unknown; inspect terminal, turn and report before explicit retry |
| Post-send blocked | Retain submission evidence and show the dialog; do not release the pending gate |
| Confirmed post-send error or exit linked to this attempt | Settle as failed, retaining delivery evidence, never as review success. Inspect errors before targeted retry; retire the batch if readiness cannot be restored safely |
| confirmed settled turn, no report | Settled without report, never pass |

Persist resolved attempts individually. Do not submit new work to a reviewer with an unresolved attempt, except for an explicit targeted wait --reprompt after inspection on the same unchanged round. Recheck stamp and brief hash before retrying.

The installed hc schema ties a bare wait to a send only for the same caller (HC_TERMINAL_ID or parent process). A new runner may immediately see the old done. Require evidence linked to this attempt: its own successful send-wait settlement, a later settled turn beyond the saved baseline on that verified terminal, or a new valid report. A blocked dialog, changed caller or message interruption is not such a settlement.

Snapshot any existing report digest before sending: an unchanged file can still validate for collect but cannot resolve a later correction. Keep unknown delivery, timeout, not_started and unchanged idle/done pending without linked evidence; report the pending state separately even for report_ready. Include pending corrections in plain wait. After checking the screen and confirming a request never ran, an explicit targeted reprompt can supersede it (repeat --message for a correction). Never infer that a correction was applied from turn advancement alone. Preserve prior attempts and targeted --message semantics.

For obsolete work, add `wait --abandon --round N --reviewers NAME`, mutually exclusive with --reprompt and --message. It is an operator attestation after checking the screen that the request did not run and the input line is empty, not cancellation. If pasted text remains or the input cannot be checked, do not abandon or submit another prompt. The runner must not clear a draft on the operator’s behalf. Require one named unresolved attempt in that round on the same verified idle/done reviewer, unchanged baseline turn and no fresh report evidence. Fail closed otherwise. Append the decision and time, leave the original evidence untouched and release only that pending gate. No input, pass, or invented delivery outcome. Delayed input cannot be ruled out by hc alone; if unsure keep waiting or retire the batch.

Run the current six-field validator after waiting, including on timeout. Keep transport evidence even when report_ready or report_invalid takes precedence. Preserve version, brief hash and partial-round coverage checks in collect.

## Risks / Trade-offs

- Shared ownership checks prevent accidental cross-run actions, not hostile changes by the same OS user. CLI check and send are not atomic for done. Avoid concurrent manual input; inspect uncertainty instead of resending.
- Reviewers inherit access to the local user's shared Core. MMR_ROLE protects runner commands only. The guide and brief must prohibit inspecting or controlling other terminals, services or remote machines through hc; this is not a sandbox.
- Status reporting and trust wording vary by harness. The default pair was exercised, not every custom command, Codex or Claude Code. Verify them during implementation; diagnose unsupported status reporting rather than guessing from text.
- Core login environment and macOS privacy grants can differ from the caller's. Record actual launch failures separately from catalog results. A normal Core restart does not guarantee conversation survival after holder or harness loss.
- hc kill does not guarantee termination of deliberately detached processes. Verify reviewer exit and report known leftovers without scanning or killing unrelated jobs.

## Migration Plan

Finish and clean existing Herdr runs with the old skill before switching. Deploy the runner and references together; reject legacy control requests with instructions to use the original version. Exercise the new CLI in a test-only HC_SESSION with scratch XDG paths shared across test batches. Roll back by cleaning hc runs with the new runner first, then restoring the previous skill as a unit. No live run crosses the cutover.

# Operate a review batch on Herdr Core

Use one orchestrator per run. The local Core is shared with other people’s work. Never stop, restart, update or reconfigure it, target a remote machine, or use an unqualified terminal command. Normal CLI calls (including status on macOS) can auto-start a Core. The runner works inside or outside a managed terminal; it does not require a parent terminal.

## First use and cutover

- Finish and clean up older session-based batches with their original skill **before** switching. Deploy the runner, its sibling `review_hc.py` and the references together. The runner skips old manifests in `list` and rejects them when selected. To roll back, clean up new batches with this runner before restoring the old skill. Never convert live manifests.
- Use `hc --version` and `hc server status --json`. The tested CLI is 0.1.22. Check version warnings and missing fields; the CLI and serving versions need not match. Install interactive harnesses with OSC 7501 status reporting in the Core's environment (see `reviewers.md`). The Core may have different PATH, provider access or macOS privacy grants than the caller. Never put secrets in launch arguments, briefs or diagnostics.
- On the first authorized real batch, check the Core identity, actual arguments, catalog results, status, ability to read the worktree and write reports, provider replies and cleanup. Treat deployment access as unverified until then. For testing, use a dedicated HC_SESSION and scratch XDG directories, never the user's Core.
- Reviewers are **not sandboxed**. MMR_ROLE prevents recursive runner control, not direct access to the Core. Keep the brief's prohibition on terminal, service and remote management. Never ask reviewers to read sibling output.

## Inspect and resume

`S` is the absolute path to `scripts/review_run.py`. Default runs are in the system temporary directory under `multi-model-review/<repo>-<hash>/<run-id>`; the OS can reclaim them. Use `--run-dir` at init for longer retention and keep that path. List finds runs in the default location only.

~~~sh
python3 "$S" list --repo "$repo_root"
python3 "$S" status --run-dir "$R"
hc server status --json
hc get --json "$address"
~~~

Use the recorded local address only. Before each manual action, match `core.id`, address, creation time, launch name, run and reviewer labels, full launch argv and launch cwd to the manifest. Neither PID, display name nor label alone authorizes control. Ignore remote results. If anything differs or lookup fails, stop on that target. Do not read its screen, send input or delete it.

After verification, use `hc read --json --lines 0 "$address"` for the visible screen. Redact private data. Never use force. Only a clearly identified startup trust dialog for the configured review directory may be answered automatically. If a harness does not report a blocked state, identify the exact directory, question and affirmative selection before assisting manually; ambiguous choices require the user. After manual resolution, retry `start` for failed launches; this can open a new conversation. Never answer unrelated permission requests just to make progress.

- `status` leaves the manifest and terminals unchanged. Use its per-attempt ownership and pending lists, not process names. The manifest stores launch intent before spawn and `address` then `created_ms` and `argv` before readiness. Verified live reviewers survive an orchestrator exit and can survive a normal Core restart. If one is confirmed lost, report loss of context before continuing.
- `liveness_unknown` is not proof of exit. For interrupted or ambiguous launches, status can show local candidate addresses from labels. These are hints only. A missing identity cannot be reconstructed from labels or an empty search. Have the operator reconcile any possible live process; if the address was never saved, report incomplete cleanup and start a fresh batch. Do not blindly launch a duplicate.

## One turn at a time

Use the runner for all sends. A short prompt points to a file. Before sending, it records the exact text, time, address, turn and prior report digest in `rounds[].prompts[name]`. One writer must own all input: idle has an atomic send guard but done requires an immediate state recheck, not `--if idle`. Never type simultaneously. An agent status, turn advance or CLI success cannot replace the validated report.

~~~sh
python3 "$S" wait --run-dir "$R" --round "$N" --reviewers "$name"
python3 "$S" collect --run-dir "$R" --round "$N"
~~~

Plain wait sends nothing. A different caller may see a stale done state; use the saved baseline, linked wait result and fresh report evidence. Read the raw outcome and `pending` separately from report validity. A valid old report cannot settle a later correction. Do not accept a pending correction or infer that it was applied without checking the report.

| Observation | Action |
| --- | --- |
| `report_ready` | Inspect verdict, evidence and current version/brief coverage. Not necessarily PASS. |
| `report_invalid` or `settled_no_report` | Inspect header problems or terminal; address only the affected reviewer. |
| `busy_not_sent` or status mismatch | Nothing sent. Inspect and finish prior work first. |
| `blocked` | Check delivery: pre-send refusal differs from a dialog after submission. Inspect before acting. |
| `timeout` (including exit zero), `interrupted` or `stalled` | Check state, screen, report and turn. A check-in, message or not_started is not completion. Wait again if work may be running. |
| `cli_timeout` or `error` | Delivery may be unknown. Inspect before retrying. A linked post-send failure ends the attempt as failed. Do not assume a dead terminal from a query error. |

After inspection, only if safe, choose **one** action:

~~~sh
# Retry work that never ran, only on unchanged materials.
python3 "$S" wait --run-dir "$R" --round "$N" --reviewers "$name" --reprompt
# Correct an existing report; repeat the message for a dropped correction.
python3 "$S" wait --run-dir "$R" --round "$N" --reviewers "$name" --reprompt --message "Fix the Version header using the brief."
# Release one obsolete, unexecuted request, not a running task.
python3 "$S" wait --run-dir "$R" --round "$N" --reviewers "$name" --abandon
~~~

Abandonment is your attestation that the request did not execute and the input line is empty. Do not abandon or send anything if a draft remains, input is ambiguous or delayed delivery is possible. Never clear a user draft. The command requires the same verified idle/done terminal, unchanged turn and unchanged report. It records a decision, sends nothing and gives no review credit. Use a fresh round for new materials. If readiness cannot be established safely, retire the batch.

## Cleanup

~~~sh
python3 "$S" cleanup --run-dir "$R"
~~~

Check `cleanup.outcome` and `remaining`. The command kills verified live reviewers, rechecks finished records before removing them, and keeps evidence. Confirmed absence on the same Core is safe. A partial cleanup is retryable; do not resume a run once cleanup starts. Record unresolved resources by name. Deliberately detached processes may survive terminal exit; do not sweep unrelated jobs.

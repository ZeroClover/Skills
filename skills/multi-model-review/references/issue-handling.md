# Issue handling, re-review, completion, and cleanup

Read this once the first-round reports are in; it carries the batch through to the final report.

## Merge

Combine duplicate findings across reports under one stable issue ID (for example `I-3`), preserving each reviewer's original ID in the record. Separate the three classes (blocking, non-blocking, and to-confirm) and store the issue list in the run directory (`issues.md` or similar) so later rounds and sessions can follow it.

## Decide whether a change is necessary

Check each claim independently, including a proposed test or fix. Neither reviewer consensus nor a reproduction with invented inputs establishes necessity. Reclassify findings on the evidence, regardless of the original label. Record the decision and its basis under the issue ID.

1. **Does it apply?** Trace the actual producer, caller, trust boundary, and relevant deployment constraints, or cite the governing requirement. Check assumptions against source, observed behavior, or the applicable contract. Reject unsupported premises and unrelated pre-existing issues. If only part holds, assess that part alone.
2. **What fails if we leave it alone?** Name the acceptance criterion and concrete impact. Fix confirmed blockers. Record real but non-blocking costs or risks without changing the work unless the user requests it. If a specific missing fact could change acceptance, investigate it before editing; do not add a precautionary fallback while uncertain.
3. **What is the smallest sufficient fix?** Weigh the likely harm against the complexity of the remedy, including its tests. If a rare edge case would require significant complexity, get the user’s agreement first. Prefer deletion, direct use of an existing guarantee, or a check at the actual boundary. Reject remedies that mirror private details, duplicate a source of truth, or widen supported behavior unnecessarily. Verify the caller-visible outcome. Add a regression test only for a real coverage gap or a project requirement; do not freeze incidental formats, timing, or call order.

For example, injecting `NaN` into a private cache does not justify a guard if its only writer guarantees finite values and no other input is supported. A mock of competing replicas does not establish concurrency in a single-instance deployment. Check whether overlapping operations are actually possible there. If the only demonstrated issue is a redundant check on a field guaranteed to be non-empty, assess that simplification on its own, not as a reason to add a replica simulator.

For disputed external behavior, prefer source code, then live probes, official docs, and community examples. Ask another reviewer about a specific unresolved acceptance question only if they can bring new evidence. Stop after two exchanges without new evidence. Report remaining material uncertainty, its impact, and what would settle it.

## Re-review

Do not start another round just to obtain agreement on a rejected or non-blocking suggestion. Reopen a settled issue only on new evidence or a relevant change. After fixes, start a new round with a new brief and a fresh version stamp, covering the fixes and their blast radius (`references/brief.md` → Later rounds). The brief lists the issue IDs addressed, the files changed, and anything else that moved. Reviewers can continue in their existing conversations for the issues they raised. When fixes touched requirements, public contracts, or a large area, ask for the affected scope to be re-checked in full rather than just the diff.

Final verdicts must refer to the final version. Unchanged parts can cite earlier results, but no report may be edited to claim a version it did not inspect, and the last change must not sit outside any reviewed round.

Send at most one pending request per reviewer at a time. After a timeout, follow `hc-orchestration.md`: inspect ownership, status, terminal output and attempt evidence before retrying. Never carry an unresolved request into another round.

## Completion

The stage is complete only when all of these hold:

1. Every configured reviewer completed a valid review of the final version. Unavailable, silent, or incomplete reviewers do not count as passing.
2. The stage's own acceptance work is done (for implementation: the agreed verification ran and passed).
3. Every evidenced blocking issue is fixed, or the user has explicitly accepted a different disposition.
4. No substantive to-confirm item that affects acceptance remains open.
5. Non-blocking findings and rejected opinions are recorded with their reasons.
6. Reports and verification evidence match the final version stamp.

On the final round, `collect` shows whether each report is valid for that round and still matches the current worktree and brief (`matches_current_version`); if `worktree_changed_since_round` or `brief_changed_since_round` is `true`, the final version has not been reviewed yet.

Unanimity is not required: reviewers do not have to withdraw preferences or state agreement. Core states (`idle`, `done`), a successful CLI exit, or a reviewer saying "done" do not replace these conditions.

On the final round, `collect` lists under `other_reviewers` every started reviewer not asked in that round, showing whether its latest valid report matches the final round's worktree stamp and brief with no changes since (`reviewed_this_version`; the two comparisons are also reported separately as `same_worktree_version` and `same_brief`). Because a brief differs between rounds whenever requirements, scope, or authorized operations changed, `reviewed_this_version: false` means that reviewer has not seen the final materials; either ask it in a final round or record explicitly why its earlier report still applies.

## Cleanup

Before ending or abandoning a batch, check that the run directory holds the briefs, all reports, the issue record, and the manifest. The default location is reclaimed by the OS, so put anything the user must keep into the final report or a `--run-dir` they chose. Then run `review_run.py cleanup --run-dir <run-dir>`: it retires only verified terminals of this run, keeping the shared Core and evidence, leaving business worktrees, branches, unsaved work, and other tasks' resources as they are. Afterward remove any temporary worktrees or test resources you created for individual reviewers (`cwd` in their spec). Name every resource that remains.

## Final report to the user

Write it in the user's language. Cover, in this order, each item as a fact with its evidence or verification result:

- Stage, change ID, final version stamp, and run ID.
- Each reviewer: configured harness, model, reasoning level (from argv), and whether it completed.
- Fixed issues with the verification performed.
- Non-blocking findings left unchanged and main rejected opinions, with reasons.
- Open items, accepted risks (such as reliance on unstable external interfaces or opaque internal behavior), and decisions needed.
- Resource cleanup result (verified terminals retired, or what remains and why).
- The stage's final decision, as its stage file words it (`references/stage-proposal.md` or `references/stage-implementation.md`), or against the user's criteria for stage `other`.

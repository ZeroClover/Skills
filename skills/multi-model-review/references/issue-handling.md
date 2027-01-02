# Issue handling, re-review, completion, and cleanup

Read this once the first-round reports are in; it carries the batch through to the final report.

## Merge

Combine duplicate findings across reports under one stable issue ID (for example `I-3`), preserving each reviewer's original ID in the record. Separate the three classes (blocking, non-blocking, and to-confirm) and store the issue list in the run directory (`issues.md` or similar) so later rounds and sessions can follow it.

## Decide whether a change is necessary

Check every claim independently, including any proposed fix or test. Neither reviewer consensus, a strong severity label, nor a reproduction built on contrived inputs or artificial timing establishes necessity. Reclassify or reject findings on the evidence, regardless of the reviewer's original label. Record each decision and its basis under the issue ID.

1. **Is the precondition realistic and in scope?** Trace the actual producer, caller, trust boundary, and stated operating model (deployment cardinality, operator workflow, concurrency), or cite the governing requirement. Verify assumptions against source code, observed behavior, or the actual upstream contract. Reject any finding that fails the brief's `Issue standard`—including contrived or hand-corrupted internal inputs, schema-violating external mocks, artificial timing harnesses or multi-replica races on single-instance workflows, unsupported topologies, unrelated pre-existing issues, or treating an intentional removal of speculative hardening as a regression when no realistic path breaks. If only part of a finding holds in practice, keep and assess that part alone.
2. **What actually fails if we leave it alone?** Name the broken acceptance criterion and observable operational impact. Fix confirmed, realistic blockers. Record real non-blocking costs or risks without changing the work unless the user requests it—do not bundle optional non-blocking tweaks into fix rounds by default, since incremental polish often triggers avoidable new issues and extra rounds. If a specific missing fact could change acceptance, investigate it before editing; do not add a precautionary fallback while uncertain.
3. **What is the cleanest, smallest sufficient fix (without patch stacking)?** Weigh practical harm against the complexity of the remedy and its tests, and check the change against the project's engineering constraints (avoid over-engineering, over-defensiveness, brittle coupling, and duplicated sources of truth).
   - Prefer deletion, direct use of an existing guarantee, or a minimal check at the true external boundary.
   - Reject remedies that mirror private internals, duplicate a source of truth, add unrequested options/hooks, or widen supported behavior unnecessarily.
   - **Never stack defensive patches onto earlier defensive patches.** If addressing a finding would pile new conditional guards onto already-patched code—or if a reviewer finds a contrived edge case inside a guard added in an earlier round—step back: reject the contrived edge case, remove the earlier speculative guard, or rewrite the touched block cleanly instead of adding another layer.
   - If a rare edge case genuinely requires significant complexity, get the user's agreement first (stating failure mode, practical likelihood, and cost).
   - Verify the caller-visible outcome. Do not obey a reviewer's request to add a mock-heavy test for a contrived input, artificial race, or private detail; add a permanent regression test only for a realistic, caller-visible failure that leaves a real coverage gap or is required by the project.

For disputed external behavior, prefer source code, then live probes, official docs, and community examples. Ask another reviewer about a specific unresolved acceptance question only if they can bring new evidence. Stop after two exchanges without new evidence. Report remaining material uncertainty, its impact, and what would settle it.

## Re-review

Do not start another round—and never cave in with defensive patches—just to obtain agreement or a `PASS` verdict on a rejected, speculative, or non-blocking item. A reviewer's `CHANGES_REQUIRED` verdict does not force a code change or another round when every blocking claim behind it has been independently verified and rejected; record the evidence-based rejection in the issue record and final report (or ask the user if the trade-off requires a decision). Reopen a settled issue only on concrete new evidence or a relevant change.

After fixing confirmed blockers, start a new round with a new brief and a fresh version stamp, covering the fixes, their blast radius, and the dispositions of rejected or deferred items (`references/brief.md` → Later rounds). Reviewers can continue in their existing conversations for the issues they raised. When fixes touched requirements, public contracts, or a large area, ask for the affected scope to be re-checked in full rather than just the diff.

Watch for diminishing returns across rounds: if a re-review round surfaces no new confirmed, realistic blockers (only non-blocking suggestions, minor polish, or rejected/contrived edge cases), stop iterating and finalize the report rather than editing code and starting another round.

Final verdicts must refer to the final version. Unchanged parts can cite earlier results, but no report may be edited to claim a version it did not inspect, and the last change must not sit outside any reviewed round.

Send at most one pending request per reviewer at a time. After a timeout, follow `hc-orchestration.md`: inspect ownership, status, terminal output and attempt evidence before retrying. Never carry an unresolved request into another round.

## Completion

The stage is complete only when all of these hold:

1. Every configured reviewer completed a valid review of the final version. Unavailable, silent, or incomplete reviewers do not count as passing.
2. The stage's own acceptance work is done (for implementation: the agreed verification ran and passed).
3. Every confirmed, realistic blocking issue is fixed, or the user has explicitly accepted a different disposition.
4. No substantive to-confirm item that affects acceptance remains open.
5. Non-blocking findings and rejected claims (including any rejected blocking claims) are recorded with their evidence and reasons.
6. Reports and verification evidence match the final version stamp.

On the final round, `collect` shows whether each report is valid for that round and still matches the current worktree and brief (`matches_current_version`); if `worktree_changed_since_round` or `brief_changed_since_round` is `true`, the final version has not been reviewed yet.

Unanimity is not required: reviewers do not have to withdraw preferences, state agreement, or change a `CHANGES_REQUIRED` verdict that rests solely on claims you verified and rejected on evidence. Core states (`idle`, `done`), a successful CLI exit, or a reviewer saying "done" do not replace these conditions.

On the final round, `collect` lists under `other_reviewers` every started reviewer not asked in that round, showing whether its latest valid report matches the final round's worktree stamp and brief with no changes since (`reviewed_this_version`; the two comparisons are also reported separately as `same_worktree_version` and `same_brief`). Because a brief differs between rounds whenever requirements, scope, or authorized operations changed, `reviewed_this_version: false` means that reviewer has not seen the final materials; either ask it in a final round or record explicitly why its earlier report still applies.

## Cleanup

Before ending or abandoning a batch, check that the run directory holds the briefs, all reports, the issue record, and the manifest. The default location is reclaimed by the OS, so put anything the user must keep into the final report or a `--run-dir` they chose. Then run `review_run.py cleanup --run-dir <run-dir>`: it retires only verified terminals of this run, keeping the shared Core and evidence, leaving business worktrees, branches, unsaved work, and other tasks' resources as they are. Afterward remove any temporary worktrees or test resources you created for individual reviewers (`cwd` in their spec). Name every resource that remains.

## Final report to the user

Write it in the user's language. Cover, in this order, each item as a fact with its evidence or verification result:

- Stage, change ID, final version stamp, and run ID.
- Each reviewer: configured harness, model, reasoning level (from argv), and whether it completed.
- Fixed issues with the verification performed.
- Non-blocking findings left unchanged and rejected claims (including any rejected blocking claims), with evidence and reasons.
- Open items, accepted risks (such as reliance on unstable external interfaces or opaque internal behavior), and decisions needed.
- Resource cleanup result (verified terminals retired, or what remains and why).
- The stage's final decision, as its stage file words it (`references/stage-proposal.md` or `references/stage-implementation.md`), or against the user's criteria for stage `other`.

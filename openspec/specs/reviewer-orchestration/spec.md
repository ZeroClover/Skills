# reviewer-orchestration Specification

## Purpose

Run independent, interactive reviewers across multiple rounds while keeping each batch's terminals and evidence separate from other work on the same machine.

## Requirements

### Requirement: Shared local execution
The review runner SHALL keep its existing subcommands, options, JSON interface for review outcomes and reviewer role guard. It MUST use only the shared local Herdr Core for new runs, without issuing service lifecycle commands, falling back to Herdr or converting legacy manifests. Normal CLI auto-start is allowed. Resource metadata SHALL identify the Core and terminals instead of sessions and panes.

#### Scenario: Backend unavailable or incompatible run
- **WHEN** live control requires a missing hc executable, an unreachable Core or a legacy session manifest
- **THEN** the runner reports the reason without launching substitutes or changing any terminal
- **AND** local version calculation and collection of existing new-format reports do not depend on a running Core

#### Scenario: Recursive review prevented
- **WHEN** a reviewer with MMR_ROLE set invokes a batch control command
- **THEN** the command refuses before creating resources or sending input

### Requirement: Parallel, independent reviewers
The runner SHALL overlap independent preflights and launches, start one fresh interactive conversation per new reviewer, and retain each started reviewer's configured identity throughout the run. Harnesses MUST be executable and report interactive status to hc. Reviewers MUST have the requested working directory, harness, model, reasoning and arguments, with MMR_ROLE=reviewer and MMR_RUN_ID set to the run ID. They SHALL survive the initiating terminal's exit without injecting notes into it.

#### Scenario: Concurrent runs with the same reviewer names
- **WHEN** two batches use the same reviewer set, including a valid 32-character name
- **THEN** the names remain unchanged in reports, each launch is distinguishable, and each batch records its own preflight result and observed launch arguments

#### Scenario: Partial launch failure
- **WHEN** one harness fails to start or never provides evidence of readiness
- **THEN** the runner records the failure without substitution, lets other reviewers proceed, and reports the missing review
- **AND** retrying start preserves verified live reviewers and refuses changes to their configuration or removal from the set

### Requirement: Per-terminal ownership
Before interacting with a terminal beyond identity lookup, the runner MUST match the recorded Core ID, local terminal address, creation time, run and reviewer labels, launch arguments and launch directory. A name or label alone SHALL NOT authorize access. The runner SHALL persist launch intent before spawning and record each allocated terminal before waiting for readiness.

#### Scenario: Reused address or failed lookup
- **WHEN** the Core changes, identity differs, or inspection fails
- **THEN** the affected target receives no input, screen read, kill or removal, and status distinguishes an unverified lookup from a mismatch or confirmed absence
- **AND** uncertainty does not trigger a replacement launch

#### Scenario: Definitive rejection before allocation
- **WHEN** launch is refused without creating a terminal
- **THEN** a later start can retry that reviewer, unlike a lost launch response or a pending spawn

#### Scenario: Interrupted startup
- **WHEN** the orchestrator exits after spawn but before recording full identity
- **THEN** the next status or retry surfaces the unresolved attempt and any matching candidates for manual inspection without adopting, deleting or duplicating a possible live reviewer

### Requirement: Safe turn dispatch
The runner SHALL submit at most one outstanding request per reviewer and retain each attempt's text, delivery evidence, available turn numbers and raw outcome separately from the report result. It MUST support both idle and done reviewers, refuse busy or blocked input, and never automatically resend on a timeout, interruption or ambiguous delivery.

#### Scenario: Re-review after normal Core restart
- **WHEN** the same Core and verified terminal survive a restart with the previous turn done and a new round is requested
- **THEN** the runner reuses that conversation and records the new turn evidence without starting another reviewer

#### Scenario: Wait expires with a successful CLI exit code
- **WHEN** the backend returns a timeout with exit code zero and no report
- **THEN** the result records timeout rather than completion, and a subsequent plain wait sends nothing
- **AND** only an explicit reprompt after checking readiness can retry an unresolved submission

#### Scenario: Recovery under a different caller
- **WHEN** a submitted attempt remains unresolved and another caller observes the same idle or done turn, or a correction still has its original valid report
- **THEN** neither observation resolves that attempt or authorizes a new round for that reviewer
- **AND** repeated selections of the same reviewer cannot produce multiple attempts in one dispatch

#### Scenario: Explicitly abandon obsolete work
- **WHEN** after inspection an operator runs `wait --abandon --round N --reviewers NAME` for an unresolved request that did not run on a verified ready terminal
- **THEN** the runner records abandonment, retains prior attempts and reports, and permits a fresh round without sending input or claiming review completion
- **AND** it refuses missing or ambiguous targets, incompatible send options, working or blocked reviewers and unverifiable identities without releasing the request

#### Scenario: Dialog during startup or dispatch
- **WHEN** a terminal requests human input
- **THEN** only an unambiguous startup trust choice for the authorized review directory may be answered automatically, with the decision recorded
- **AND** other dialogs remain unanswered and are reported for inspection, distinguishing refusal before sending from blocking after delivery

### Requirement: Evidence-based round results
The runner MUST retain versioned briefs, per-reviewer reports, targeted corrections and existing collection semantics. Only a report matching the run, reviewer, round, stage and version with a single allowed verdict SHALL yield report_ready. Readiness is not a passing verdict. Neither terminal state nor turn advancement alone proves review completion.

#### Scenario: Missing, malformed or stale evidence
- **WHEN** a turn ends without a report or with an incorrect header
- **THEN** the runner distinguishes missing from invalid evidence and permits a targeted retry without re-prompting other reviewers
- **AND** a valid report is not re-requested unless an explicit targeted correction is supplied

#### Scenario: Version drift
- **WHEN** a brief declares a different version before dispatch
- **THEN** the round is refused before any prompt is sent
- **AND** if the worktree or brief changes after dispatch, collection flags the earlier evidence as not current

### Requirement: Recoverable cleanup
Status SHALL leave manifests and terminals unchanged. Cleanup SHALL end and remove only verified run terminals, including failed launches with known ownership, retain the run evidence and record progress and unresolved resources. It MUST be safe to repeat after partial completion without affecting unrelated terminals, branches or worktrees.

#### Scenario: Mixed resources on a shared Core
- **WHEN** cleanup encounters a verified live terminal, a verified finished terminal, an already removed terminal and an unverifiable target
- **THEN** it closes the live one, removes both verified records, treats confirmed absence as already clean and reports incomplete cleanup for the unverifiable target
- **AND** a retry leaves unrelated terminals and the shared Core running

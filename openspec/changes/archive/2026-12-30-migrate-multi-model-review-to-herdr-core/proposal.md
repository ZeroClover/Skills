# Proposal

## Why

The review skill runs a headless Herdr server per batch and manages shell readiness, tabs and panes to reach four interactive reviewers. Herdr Core can launch those reviewers directly and expose turn and delivery evidence, but sharing a Core requires verifying which terminals a batch actually owns.

## What Changes

- **BREAKING**: Require `hc` instead of `herdr` for orchestration. Replace session and pane metadata in JSON and manifests with Core and terminal identities. Harness names now select executable programs, not Herdr kinds; each needs OSC 7501 status reporting, natively or via integration. Finish and clean up old runs before upgrading; do not convert or control them with the new runner.
- Use the shared local Core. Start reviewers and run model preflights concurrently, keep conversations independent of the initiating terminal, and verify each terminal before acting on it. Allow normal CLI auto-start, but never explicitly start, stop, restart or update the shared service.
- Track attempts, turns, blocked input and ambiguous delivery across waits and re-reviews. Preserve the existing report, version and brief checks as the authority for review completion.
- Add `wait --abandon` to release a specific unresolved request without re-sending stale work. Keep existing command names, options, the reviewer configuration format, default models, reasoning levels, review stages and issue workflow. Update the skill's recovery and manual operation instructions.

## Capabilities

### New Capabilities

- `reviewer-orchestration`: Launch and identify independent reviewers, dispatch rounds, recover interrupted work and retire only verified batch resources.

### Modified Capabilities

## Impact

Changes `skills/multi-model-review/scripts/review_run.py`, `SKILL.md`, the review brief template and related references. Consumers of backend-specific JSON must use terminal metadata. No new Python dependency, remote execution, per-run Core, dual backend or change to review policy. Faster startup is expected; model response times are not a performance target.

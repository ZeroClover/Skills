---
name: create-commit
description: "Draft and create Git commits from explicitly named files, staged changes, or the whole worktree. Follows the repository's COMMIT_GUIDELINES.md, otherwise Conventional Commits in English, defaulting to a single-line subject. In interactive sessions, asks for approval with the exact commit message before committing."
allowed-tools: Bash(git *)
---

# Create Commit

Draft commit message(s) from the selected Git changes, confirm with the user in interactive sessions, create the commit(s) and any requested push or PR, and finish with a short commit confirmation.

## Select the files

Use the first scope that applies:

1. **Named files:** the user named specific paths -> commit only those with `git commit --only -- <files>`, leaving other staged changes untouched.
2. **Staged changes:** the index already has staged changes -> commit only what is staged.
3. **Whole worktree:** nothing is staged -> stage everything with `git add -A`.

If a named file does not exist or has no diff, or there is nothing to commit, stop and report what `git status` shows.

## Write the message

Check for `COMMIT_GUIDELINES.md` at the repository root. When present, follow it; the defaults below cover only what it leaves open. Otherwise, read `git log -n 20 --pretty=format:%s` only to reuse the repository's existing scopes.

Defaults:

- **Default to a single line:** Write one line in Conventional Commits format: `<type>(<scope>): <subject>` (use `!` before `:`, as in `feat(api)!: ...`, for a breaking change). Most commits—including multi-file features, bugfixes, and refactors—belong on a single line passed with `git commit -m "<subject>"`, because history is scanned via `git log --oneline` and the diff already records what changed.
- **Language and wording:** Write in English regardless of the conversation language, unless the user or `COMMIT_GUIDELINES.md` asks for another language. Name the main outcome in imperative mood, around 72 characters. When one commit spans several files for a single goal, capture the primary change rather than listing parts; an accurate subject slightly over 72 characters beats a vague shorter one. Add a scope when it clarifies, preferring scopes already used in the repository.
- **Keep bodies rare and minimal:** Add a short body (one or two plain sentences after a blank line) only when the user asks for one or when a future reader would misread the diff without external context—such as a non-obvious workaround for an upstream bug, a revert triggered by a production issue, or a required manual migration step. Skip bodies that merely summarize the diff, explain routine features or refactors, or list changed files; omit bullet lists and unrequested footers.

<examples>
<example name="multi-file-fix">
Changes: updated CLI exit code, config loader, and usage doc so missing app.toml exits with status 2.
Message:
fix(cli): exit with status 2 when app.toml is missing
</example>

<example name="multi-file-refactor">
Changes: extracted retry backoff logic across 5 payment files, updated config schema, and adjusted unit tests.
Message:
refactor(payments): extract retry backoff handling from checkout flow
</example>

<example name="breaking-change-self-explanatory">
Changes: removed deprecated v1 token endpoint and updated routes and tests to require v2.
Message:
feat(auth)!: remove v1 token endpoint
</example>

<example name="rare-short-body-needed">
Changes: disabled HTTP/2 connection reuse in gateway client (one-line config flip with no obvious cause in the diff).
Message:
fix(gateway): disable HTTP/2 connection reuse

Upstream load balancer drops idle HTTP/2 streams without GOAWAY, causing intermittent 502 errors on pooled connections.
</example>

<example name="split-unrelated-worktree-changes">
Changes (whole worktree): fixed cache lock race in store.go and store_test.go, and updated install links in README.md.
Commit 1 (`store.go`, `store_test.go`):
fix(store): lock cache reads during eviction
Commit 2 (`README.md`):
docs: update installation links in README
</example>
</examples>

## Decide whether to confirm

Commit directly without asking when either applies:

- The user explicitly asked to commit without confirming the message.
- The run is non-interactive (`claude -p`, `codex exec`, `agy -p`, CI, or a script) where nobody can answer a question.

On the direct path, decide any logical split yourself, create the commit(s), and push only if the user asked to push.

In all other cases, pause for approval through the confirmation flow below before running `git commit`. Once approved, complete the commit and any requested push or PR without extra pauses.

## Confirmation flow

### Keep the proposal self-contained

Command output, tool calls, and thinking are often collapsed in the UI, so the user reliably sees only your reply text and the question itself.

- **Put every message verbatim in the question:** Place every complete proposed commit message in the question tool call, in one place only (the question text, or the tool's preview field; if the preview field is per-option, put the same proposal on every option and keep the question text brief). Write each message itself rather than referring to "the draft above".
- **Show each message once:** Leave reply text before the question call empty or to one brief line without repeating the commit message.
- **Messages only:** Omit file lists, `git diff --stat`, line counts, and change summaries. The single exception is a proposed split, where each commit gets one short scope note naming its directory or key paths so the user can see how changes are divided.
- **Commit only what was approved:** If anything changes after feedback, ask again with the revised message verbatim.

### Ask in one question call

Use the agent's structured question tool so the user can pick an option (offer approve and reject choices, plus free-form input when the tool does not provide one automatically). Without a structured question tool, end the turn with the proposal followed by these two questions as a numbered list:

1. **Commit proposal:** Usually one commit message. When whole-worktree selection covers unrelated logical changes (such as a bugfix mixed with an unrelated feature or refactor), propose separate commits with each commit's message and short scope note. If the user rejects a split without other direction, propose a single commit and ask again. If a rejection gives no direction, ask what to change.
2. **After committing:** Don't push, push to upstream, push and create a PR, or push and create a draft PR.

### Branch for a PR

When the user chooses a PR or draft PR:

- If `HEAD` is on a branch, ask whether to push that branch; suggest new branch names when warranted (for example, when on the default branch).
- If `HEAD` is detached, offer several branch names to choose from.
- Name branches after the change with its Conventional Commits type prefix (`feat/`, `fix/`, `refactor/`), omitting agent or model names.
- Create or switch to the chosen branch if needed, push, and open the PR with `gh pr create` (adding `--draft` for a draft PR).

## Report

Lead with the outcome. Report only:

- Each created commit's short hash and subject (run `git log --oneline -n <count>` if you need to read them back).
- The pushed branch or PR URL, if you pushed or opened a PR.
- A brief scope note only when uncommitted changes remain in the worktree (for example, when committing only named files or staged changes).

Omit file lists, `git log --stat`, `git diff --stat`, insertion/deletion counts, per-file change summaries, and internal rule numbers.

If a commit, push, or PR fails, report the raw error and a concrete next step.

<examples>
<example name="single-local-commit">
Committed `8d31b41` `fix(cli): exit with status 2 when app.toml is missing`.
</example>

<example name="staged-only-with-push-and-pr">
Committed staged changes only (other worktree edits remain):
- `a1b2c3d` `fix(store): lock cache reads during eviction`

Pushed `fix/lock-cache-reads` and opened PR #42: https://github.com/org/repo/pull/42
</example>
</examples>

---
name: create-commit
description: "Draft and create Git commits from explicitly named files, staged changes, or the whole worktree. Follows the repository's COMMIT_GUIDELINES.md, otherwise Conventional Commits in English, defaulting to a single-line subject. In interactive sessions, asks for approval with the exact commit message before staging or committing."
allowed-tools: Bash(git *)
---

# Create Commit

Select the changes in scope, draft commit message(s), pause for approval in interactive sessions before mutating Git state, create the commit(s) and any requested push or PR, and finish with a minimal commit confirmation.

For a draft-only request, complete steps 1 and 2 and return the message without changing Git state.

## 1. Determine scope and plan splits

Inspect the repository state without staging or committing yet. Use the first matching scope:

1. **Named files:** the user specified paths -> include only those paths, leaving other staged or unstaged changes untouched.
2. **Staged changes:** the index already has staged changes -> include only what is staged.
3. **Whole worktree:** nothing is staged -> include all modified, deleted, and untracked files.

Stop and report `git status` if a named path is absent from both Git and disk, has no changes, or there is nothing to commit. A tracked deletion counts as a change. For a partially staged file, draft from its working-tree content under named-file scope and from the index under staged scope.

**Splitting commits:** Consider splitting only under whole-worktree scope, and only when the worktree mixes clearly unrelated changes (such as a bugfix alongside an unrelated feature or docs overhaul). Keep cohesive code, test, and doc edits for the same change in one commit.

## 2. Draft the commit message

Check for `COMMIT_GUIDELINES.md` at the repository root. When present, follow it strictly and use the defaults below only for aspects it leaves open. Otherwise, read `git log -n 20 --pretty=format:%s` strictly to learn existing scopes—do not imitate non-conventional formats, emoji, PR numbers, or multi-line styles from history.

Defaults:

- **Format:** Conventional Commits: `<type>(<scope>): <subject>` (use `!` before `:`, as in `feat(api)!: ...`, for a breaking change). Add a scope when it clarifies, preferring scopes already used in the repository.
- **Language:** English regardless of conversation language, unless the user or `COMMIT_GUIDELINES.md` requests another language.
- **Subject:** Imperative mood naming the primary outcome, around 72 characters. Summarize the main goal rather than listing every file or sub-change; an accurate subject slightly over 72 characters beats a vague shorter one.
- **Default to one line:** Most commits—including large multi-file features, bugfixes, and refactors—belong on a single line (`git commit -m "<subject>"`), because history is scanned via `git log --oneline` and the diff already records every changed line.
- **Rare minimal body:** Add one or two plain sentences after a blank line only when the user requests a body or when a future reader would misjudge the diff without external context (such as an upstream bug workaround, a production-incident revert, or a required manual migration step). Omit diff recaps, routine feature or refactor explanations, file lists, bullet lists, and unrequested footers.

## 3. Confirm or commit directly

Commit directly without pausing when either applies:

- The user explicitly asked to commit without confirming the message.
- The session is non-interactive (`claude -p`, `codex exec`, `agy -p`, CI, or a script) where nobody can answer.

On the direct path, finalize any split yourself, execute the commit(s), and push only if asked.

In all other cases, run the confirmation flow below before staging or committing. Once approved, execute the commit(s) and any chosen push or PR to completion without extra check-ins.

### Confirmation flow

Because tool output, thinking, and intermediate commentary are often collapsed in the UI, the user reliably sees only the structured question itself or your final message.

- **Self-contained proposal:** Put every proposed commit message verbatim in one place only: inside the question tool call (the question text, or the tool's preview field—repeating the same proposal on per-option previews while keeping the question text brief), or in your final message when no question tool exists. Never leave the proposal only in intermediate commentary or refer to "above".
- **Show each message once:** Leave any text before the question call empty or to one brief line without repeating the message.
- **Messages only:** Omit file lists, diff stats, line counts, and change summaries. For a proposed split only, add one short scope note per commit naming its directory or key paths.

Ask both items in one structured question call (with approve/reject choices, plus free-form input if the tool does not add one automatically; without a question tool, put the proposal verbatim followed by these two numbered questions in your final message):

1. **Commit proposal:** Approve or reject the proposed message(s). On a rejected split without direction, propose a single combined commit and ask again; on a bare rejection, ask what to change. Re-confirm verbatim if any message changes.
2. **After committing:** Don't push, push to upstream, push and create a PR, or push and create a draft PR.

### Branch for a PR

Only when the user chose a PR or draft PR:

- If `HEAD` is on a branch, ask whether to push it; suggest new branch names when warranted (such as on the default branch).
- If `HEAD` is detached, offer several branch names.
- Prefix branch names with the Conventional Commits type (`feat/`, `fix/`, `refactor/`), describe the change, and leave out agent or model names.
- Create or switch to the chosen branch if needed, push, and run `gh pr create` (with `--draft` for a draft PR).

## 4. Execute the commit

Recheck the selected changes before committing. If they differ from the approved scope, confirm the revised proposal first. Commit the exact approved message(s) without bypassing hooks (`--no-verify`):

- **Named files:** If any named path is untracked, stage those untracked paths first (`git add -- <untracked>`), then run `git commit --only ... -- <files>` so other staged changes remain untouched.
- **Staged changes:** Commit the index directly (`git commit ...`).
- **Whole worktree:** For a single commit, run `git add -A` then `git commit ...`. For a split, stage each commit's paths separately (`git add -- <paths>`) before each `git commit ...`.

Before pushing, verify each recorded message and its paths against the proposal. Stop before publishing if they differ and report the mismatch.

## 5. Report the outcome

Lead with what happened. Report only:

- Each created commit's short hash and subject (use `git log --oneline -n <count>` if needed).
- The pushed branch or PR URL, if you pushed or opened a PR.
- A short scope note only when uncommitted changes remain in the worktree (for example, after committing only named files or staged changes).

Omit file lists, `git log --stat`, `git diff --stat`, insertion/deletion counts, per-file summaries, and internal rule numbers.

If a commit, hook, push, or PR fails, report the raw error and a concrete next step.

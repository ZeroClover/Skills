---
name: create-commit
description: "Draft and create Git commits (and optional push or PR) from explicitly named files, staged changes, or the whole worktree. Use when asked to commit changes or draft a commit message; not for general Git history inspection or branch management."
allowed-tools: Bash(git *), Bash(gh pr create *)
---

# Create Commit

Select the changes in scope, draft commit message(s), pause for approval in interactive sessions on any unsettled choice before mutating Git state, create the commit(s) and any requested push or PR, and finish with a minimal confirmation.

For a draft-only request, complete steps 1 and 2 and return the message without changing Git state.

## 1. Determine scope and plan splits

Inspect the repository state without staging or committing yet. Use the first matching scope:

1. **Named files:** the user specified paths -> include only those paths, leaving other staged or unstaged changes untouched.
2. **Staged changes:** the index already has staged changes -> include only what is staged.
3. **Whole worktree:** nothing is staged -> include all modified, deleted, and untracked files.

Stop and report `git status` if a named path is absent from both Git and disk, has no changes, or there is nothing to commit. A tracked deletion counts as a change. For a partially staged file, draft from its working-tree content under named-file scope and from the index under staged scope.

**Splitting commits:** If the user already requested a single commit or a specific split, follow that directly without proposing an alternative. Otherwise, consider splitting only under whole-worktree scope, and only when the worktree mixes clearly unrelated changes (such as a bugfix alongside an unrelated feature or docs overhaul). Keep cohesive code, test, and doc edits for the same change in one commit.

## 2. Draft the commit message

Check for `COMMIT_GUIDELINES.md` at the repository root. When present, follow it and use the defaults below only for aspects it leaves open. Otherwise, read `git log -n 20 --pretty=format:%s` to learn existing scopes while keeping the defaults below for format and style (so legacy non-conventional formats, emoji, PR numbers, or multi-line habits do not leak in).

Defaults:

- **Format:** Conventional Commits: `<type>(<scope>): <subject>` (use `!` before `:`, as in `feat(api)!: ...`, for a breaking change). Add a scope when it clarifies, preferring scopes already used in the repository.
- **Language:** English regardless of conversation language, unless the user or `COMMIT_GUIDELINES.md` requests another language.
- **Subject:** Imperative mood naming the primary outcome, around 72 characters. Summarize the main goal rather than listing every file or sub-change; an accurate subject slightly over 72 characters beats a vague shorter one.
- **Default to one line:** Most commits—including large multi-file features, bugfixes, and refactors—belong on a single line (`git commit -m "<subject>"`), because history is scanned via `git log --oneline` and the diff already records every changed line.
- **Rare minimal body:** Add one or two plain sentences after a blank line only when the user requests a body or when a future reader would misjudge the diff without external context (such as an upstream bug workaround, a production-incident revert, or a required manual migration step). Skip diff recaps, routine explanations, and unrequested footers.

## 3. Confirm or commit directly

Commit directly without pausing when any of these applies:

- The user explicitly asked to commit without confirming the message, or provided the exact commit message verbatim to commit.
- The session is non-interactive (headless CLI, CI, or script) where nobody can answer.

On the direct path, finalize any unstated split yourself, execute the commit(s), and push or open a PR only if explicitly requested.

In interactive sessions, skip any question whose intent the user already stated—for example, whether to split into multiple commits, keep commits local, push, or open a (draft) PR. Never push or open a PR unless the user explicitly requested or approved it. Once approved, execute the commit(s) and any chosen push or PR to completion without extra check-ins.

### Confirmation flow

Because tool output, thinking, and intermediate commentary are often collapsed in the UI, the user reliably sees only the structured question itself or your final message.

- **Self-contained proposal:** Put every proposed commit message verbatim once inside the user-visible approval prompt (in the question tool call if available, otherwise in your final message)—never leave the proposal only in intermediate commentary or refer to "above".
- **Minimal preamble:** Leave any text before a question tool call empty or to one brief line without repeating the message.
- **Keep it scannable:** Show only the proposed message(s) (plus one short directory/path scope note per commit only when proposing a split), so the user can review exact wording without diff recap clutter.

Ask only the unsettled items in one structured question call (or as numbered items in your final message when no question tool exists):

1. **Commit proposal** *(skip if the user waived message confirmation)*: Approve or reject the proposed message(s). On a rejected split without direction, propose a single combined commit and ask again; on a bare rejection, ask what to change. Re-confirm verbatim if any message changes.
2. **After committing** *(skip if the user already stated whether to keep local, push, or open a PR)*: Don't push (default), push to upstream, push and create a PR, or push and create a draft PR.

### Branch for a PR

Only when the user requested or chose a PR or draft PR:

- If the user already specified a target branch, use it. Otherwise, if `HEAD` is on a branch, ask whether to push it (suggesting new branch names when on the default branch); if `HEAD` is detached, offer several branch names.
- Prefix suggested branch names with the Conventional Commits type (`feat/`, `fix/`, `refactor/`), describe the change, and leave out agent or model names.
- Create or switch to the chosen branch if needed, push, and run `gh pr create` (with `--draft` for a draft PR).

## 4. Execute the commit

Recheck `git status` and the selected changes before staging or committing. If they differ from the approved scope, confirm the revised proposal first. Commit the exact approved message(s) without bypassing hooks (`--no-verify`):

- **Named files:** If any named path is untracked, stage those untracked paths first (`git add -- <untracked>`), then run `git commit --only ... -- <files>` so other staged changes remain untouched.
- **Staged changes:** Commit the index directly (`git commit ...`).
- **Whole worktree:** After confirming `git status` matches the approved scope, run `git add -A` then `git commit ...` for a single commit; for a split, stage each commit's paths separately (`git add -- <paths>`) before each `git commit ...`.

Before pushing, verify each recorded message and its paths against the proposal. Stop before publishing if they differ and report the mismatch.

## 5. Report the outcome

Lead with what happened. Report only:

- Each created commit's short hash and subject (use `git log --oneline -n <count>` if needed).
- The pushed branch or PR URL, if you pushed or opened a PR.
- A short scope note only when uncommitted changes remain in the worktree (for example, after committing only named files or staged changes).

Keep the confirmation to those lines—omit file lists, diff stats, and internal rule numbers.

If a commit, hook, push, or PR fails, report the raw error and a concrete next step.

---
name: create-commit
description: "Draft and create Git commits from explicitly named files, staged changes, or the whole worktree. Follows the repository's COMMIT_GUIDELINES.md, otherwise Conventional Commits in English. In interactive sessions, shows the exact draft for approval before committing."
allowed-tools: Bash(git *)
---

# Create Commit

## Select the files

Use the first rule that applies:

1. The user named files: commit only those, with `git commit --only -- <files>` so other staged changes stay out.
2. The staging area has changes: commit only what is staged.
3. Otherwise: stage the whole worktree with `git add -A`.

If a named file doesn't exist or has no changes, or there is nothing to commit at all, stop and report what `git status` shows.

## Write the message

Read `COMMIT_GUIDELINES.md` at the repository root. When it exists it governs, and the defaults below cover only what it leaves open. Without it, read recent subjects (`git log -n 20 --pretty=format:%s`) only to learn which scopes the repository uses.

Defaults:

- Conventional Commits: `<type>(<scope>): <subject>`. Add a scope when it clarifies, preferring scopes the repository already uses.
- English, whatever the conversation language, unless the user or the guidelines ask for another language.
- A single line: the subject alone, with no body. People read history through one-line views such as `git log --oneline`, and the diff already records which files and lines changed, so a body that restates it adds reading without adding information.
- The subject names the main change in about 72 characters. When a commit does several things, name the one that matters most instead of listing them all; an accurate subject a little over 72 characters beats a vague shorter one.
- Add a body only when a later reader would misjudge the commit without it: a reason the diff doesn't show, a breaking change, or a step others must take. Keep it to one to three short lines about why, and leave out per-file bullets, summaries of the diff, and restatements of the subject.

## Decide whether to confirm

Commit directly with your draft when either holds:

- The user explicitly asked you to commit without confirming the message.
- The run is non-interactive: a one-shot invocation such as `claude -p`, `codex exec`, or `agy -p`, or a CI job or script, where nobody can answer a question.

On this path, decide any split yourself, commit, and push only if the user asked for it. In every other case run the confirmation flow.

## Confirmation flow

### Put the proposal inside the question

The user reliably sees two things: your reply text and the question itself. Command output, other tool calls, and your thinking are often collapsed or hidden, so a draft that exists only there never reaches the user. Every question that asks for approval therefore carries the proposal itself:

1. The question call contains, verbatim, every complete commit message under review, including the body when there is one. Put it in exactly one place: the question text, or a field the tool offers for multi-line previews. A per-option preview field gets the same content on every option, and the question text then stays a short question.
2. The proposal is the messages and nothing else. Leave out file lists, diff stats, and change summaries: the file-selection rules already fixed what goes in, and extra content buries the message the user is approving. A proposed split is the one exception, because the user needs to see what each commit holds: give each commit one short scope line naming a few paths or a directory.
3. Show each message once, in the question. Any reply text before the question call stays to a short line, such as which file-selection rule applied, without repeating the message: the user reads both, so a second copy only adds length.
4. Before sending, read the question payload on its own: the user can read each exact message from it. Write the message itself wherever you would point to it ("the message above", "the draft").
5. Commit exactly what was approved. If anything changes afterward, show the new version the same way and ask again.

Ask through the agent's structured question tool so the user can answer by picking an option. Offer approve and reject choices, plus a free-form answer when the tool doesn't add one itself. If a rejection comes without direction, ask what to change. Without a question tool, end the turn with the proposal followed by the questions as a numbered list.

### Ask in one question call

1. **The proposal.** Usually one commit message. When rule 3 selected the whole worktree and the changes form several logical commits, such as unrelated features or a fix mixed with a refactor, propose the split with each commit's message and scope line. If the user rejects a split without other direction, propose a single commit and ask again.
2. **After committing.** Push to the upstream, push and create a PR, push and create a draft PR, or don't push.

### Branch for a PR

If the user chose a PR option and HEAD is on a branch, ask whether to push under its name; offer new names when there is a reason, such as the branch being the default branch. On a detached HEAD, offer several names to pick from. Branch names describe the change and start with its Conventional Commits type (`feat/`, `fix/`); the agent's or model's name stays out of them. Then push and open the PR with `gh pr create`, adding `--draft` for a draft.

## Report

After committing, say in one sentence which file-selection rule applied, then show the output of `git log --stat --oneline -n <number of commits>`. That output already carries each subject, so write out a message separately only when it has a body. If a commit fails, give the raw error and a concrete next step.

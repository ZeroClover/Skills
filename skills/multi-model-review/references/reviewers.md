# Reviewer configuration

Read this when choosing the reviewer set, when a reviewer fails to start, or when the user asks for a different harness or model mix.

## Default set

`assets/default-reviewers.json` holds the default four. They apply only when the user has not named harnesses or models for this review; an explicit user choice replaces the set, including reasoning levels. A run keeps the set it started with: `start` without `--reviewers` on an existing run reuses that set rather than the defaults.

| Name | Harness | Model | Reasoning | Extra |
|------|---------|-------|-----------|-------|
| astra | pi | zero-aicoding-codex/gpt-6.3-astra | high | |
| gemini | agy (Antigravity CLI) | gemini-4-neon-xhigh | xhigh | `--dangerously-skip-permissions` |
| claude | pi | zero-aicoding-claude/claude-opus-5-6 | high | |
| muse | pi | zero-ai/muse-ember-1.1 | max | |

Notes on defaults:

- **Antigravity `--dangerously-skip-permissions`:** Auto-approves all tool permission prompts inside that reviewer so headless runs do not stall when reading briefs or writing reports under `$TMPDIR` (outside the worktree). Because it bypasses Antigravity's interactive write and command gates, read-only review boundaries rely on the brief rather than harness prompts. Prefer `--sandbox` with `--mode auto` only when every authorized read/write fits inside the sandbox. This flag does not change permissions on the outer task.
- **Claude Opus 5.6 via `pi`:** Effort calibration on Opus 5.6 differs from Opus 5.5 (`medium` is its default; `high` is the default here for review depth without `xhigh` latency). Because `pi` calls the API directly, verify that the configured provider supports Opus 5.6's retention/ZDR requirements, sufficient `max_tokens` headroom (64k–128k for thinking plus compaction summaries), and idle-timeout resets on empty `thinking_delta` keepalives.

## Spec format

Pass `--reviewers <file>` to `review_run.py start` with a JSON list:

```json
[
  {"name": "astra", "harness": "pi", "model": "zero-aicoding-codex/gpt-6.3-astra", "reasoning": "high"},
  {"name": "gemini", "harness": "agy", "model": "gemini-4-neon-xhigh", "reasoning": "xhigh",
   "extra_args": ["--dangerously-skip-permissions"]},
  {"name": "claude", "harness": "pi", "model": "zero-aicoding-claude/claude-opus-5-6", "reasoning": "high"},
  {"name": "custom", "harness": "opencode", "model": "provider/model", "reasoning": "high",
   "args": ["--model", "provider/model", "--variant", "high"]}
]
```

- `name`: unique within the run, matching `[a-z][a-z0-9_-]{0,31}`; independent of the generated terminal name.
- `harness`: an executable name or path (no leading dash or equals sign) available to the Core. It must report OSC 7501 status, natively or via integration. A live program without status cannot be treated as a ready reviewer. Templates exist for `pi`, `agy`, `codex`, and `claude`; any other kind needs explicit `args`.
- `model`, `reasoning`: always required, even when `args` is set explicitly, because the manifest and report header record them.
- `cwd`: optional working directory for this reviewer's terminal, used when its verification writes files (default: the run's worktree). Any temporary worktree you create for this is a batch resource: remove it after `cleanup`, or name it as remaining. A temporary worktree must contain the same content as the reviewed version: with uncommitted changes, `git worktree add` alone gives a clean checkout, so apply the diff and copy untracked files, or commit first. `start` records `cwd_version` and `cwd_matches_worktree_version` for such a reviewer (with the same exclusions mapped into the temporary worktree); `false` means its report describes different content than the round's stamp.

Argument templates (followed by `extra_args`). Explicit `args` replace the template; for Codex the runner ensures one `--no-daemon` option even with custom arguments. Use interactive mode and keep secrets out of arguments.

| Harness | Program arguments | Supported reasoning levels |
|---------|----------------------|----------------------------|
| pi | `--model <provider/model> --thinking <level>` | Model-dependent (e.g., `low`, `medium`, `high`, `xhigh`, `max`). GPT-6.3 Astra rejects `none`/`minimal`; Claude Opus 5.6 rejects `off`/`disabled`. |
| agy | `--model <id from agy models> --effort <level>` | CLI accepts `none\|low\|medium\|high\|xhigh\|max`, but `gemini-4-neon` supports `low\|medium\|high\|xhigh` only (not `none`/`minimal`/`max`), and `--effort` does not apply to `gemini-pro-orchestrator*`. Pairing `gemini-4-neon-xhigh` with `--effort xhigh` is harmlessly redundant on Neon. |
| codex | `--no-daemon -m <model> -c model_reasoning_effort="<level>"` | Model-dependent (`low`, `medium`, `high`, `xhigh`, `max` for GPT-6.3 Astra). |
| claude | `--model <model> --effort <level>` | Model-dependent (`low`, `medium`, `high`, `xhigh`, `max` for Opus 5.6). |

Pi stays interactive for OSC 7501 and follow-up rounds. Both the catalog check and launch use `PI_REVIEW_ARGS` in `scripts/review_run.py`: no skills, and only the listed extension entry points under the Core user's `~/.pi/agent/` and Pi built-ins. Check those paths after package upgrades. This policy also applies to explicit `args`. Adding `-e`, `--extension` or `--skill` in the effective options fails that reviewer before launch; the others continue. Project instructions still load. Start a new run to apply the policy to already running reviewers.

Fresh directories can require manual trust for Codex and Claude Code. Their real turns were verified after manual assistance, not unattended trust. Even an idle harness can still be starting: hc can return `unavailable` before the first turn. Treat delivery as unknown. Verify the screen is empty and the turn has not started before a targeted retry (see `hc-orchestration.md`).

## Verifying configuration

Evidence of what a reviewer runs, strongest first:

1. `reviewers[].argv` in `manifest.json`: the launch arguments from `hc get`, including the environment wrapper, checked against `requested_argv` before use.
2. The harness status line in the terminal, for example `gpt-6.3-astra • high` in pi, `Gemini 4 Neon · xhigh` in Antigravity, or `GPT-6.3-Astra high` in Codex; `start` stores the last screen lines under `screen_after_start`.
3. The process command line (`process_cmdline`), only where the harness keeps it: Antigravity does; pi rewrites it to a bare `pi`.
4. Never the model's own statement about what it is.

`start` also records `preflight` from a catalog check via local `hc exec` in the configured directory: `listed` when `pi --offline --list-models` (pi's cached catalog, which includes online providers once fetched) or `agy models` shows the exact model; `not_listed` when it does not; `not_checked` for other harnesses; or `check_failed: <reason>` when the catalog command itself failed. `not_listed` usually means the provider catalog was never cached or failed to load, and the agent may still fail at its first prompt. The first round's result is the real availability check.

## When a reviewer is unavailable

A reviewer that fails to start, never produces a report, or reports on the wrong version does not count as a completed review. Keep the configured identity: do not swap in another model or lower the reasoning level on your own. Run the remaining reviewers, finish their rounds, then report the missing reviewer with the recorded error (`manifest.json` → `reviewers[].error`, `screen_at_failure`, or `failed_starts`). The user decides whether to accept a reduced set or to retry. Running `start` again (without `--reviewers`, so the run's own set is used) reuses a live started reviewer. A definitive launch failure or verified lost reviewer can be retried in a fresh conversation; report the lost context. Resolve ambiguous launches manually first (see `hc-orchestration.md`). To change the harness, model, or reasoning of a reviewer that already started, give it a new name or start a new run; `start` refuses to alter or drop a started reviewer, so the manifest never disagrees with what is running.

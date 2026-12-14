# Acceptance Criteria — toolkit-rollout-1213

> Written before implementation. The Close pass reconciles these
> against the test suite.

- **AC1** — Running `install/stow` once on a machine still in the pre-#139 layout, after `git pull && git submodule update --init`, leaves `pi`, Claude's local state and every agy link working with no hand step.
- **AC2** — Untracked files from the old `dotfiles/{claude,gemini,pi}` package dirs (Claude history, `CLAUDE.local.md`, settings.local.json, credentials, telemetry, pi binary, npm, auth, sessions) end up in the matching place under `agent-toolkit/`.
- **AC3** — A file already present under `agent-toolkit/` is never overwritten by a file from an old dir; the old file stays where it was.
- **AC4** — An empty `{}` auth.json written after the relink does not win over the real auth.json.
- **AC5** — Every link under `$HOME` that points into the removed `dotfiles/{claude,gemini,pi}` dirs (such as `~/.gemini/statusline.sh` and `~/.gemini/config/hooks/claude-security-adapter.py`) is relinked so it works, and a link into `dotfiles/scripts/` is touched only when its target no longer exists.
- **AC6** — A second `install/stow` run changes nothing.
- **AC7** — The migration is shown with a run in a synthetic HOME, never this machine's real HOME.
- **AC8** — A job moves dotfiles' `agent-toolkit` pin to the newest `toolkit-*` tag through a PR with auto-merge, gated by the ruleset's required `script-tests` check.
- **AC9** — The pin-bump job's dry run on the current state reports no change (the pin is already at `toolkit-2026-W50`).
- **AC10** — The pin-bump job opens a PR when pointed at a newer test tag.
- **AC11** — The #508 release-label writer reads the right repo now that the toolkit lives in the submodule.
- **AC12** — `herdr-worktree` run from a submodule checkout (such as `~/dotfiles/agent-toolkit`) creates the worktree beside the superproject, as `<superproject parent>/<submodule>-<suffix>`.
- **AC13** — `herdr-worktree` behaves as before from a normal checkout, a bare-layout checkout and a linked worktree, and still refuses a separate-git-dir repo.
- **AC14** — The README's links to the agent-evals doc, the improvement-loop doc and the ticket lifecycle doc point at their new place under `agent-toolkit/`, and the old dotfiles copies of the two docs are gone.

## Damage-path additions

- **AC15** — If moving state fails, `install/stow` reports the failure and does not relink `~/.claude` away from state that did not move.
- **AC16** — A checkout whose old package dirs are still tracked by git (not yet pulled) has nothing moved from them.
- **AC17** — A pin and a tag that have diverged, or a pin missing from the toolkit history, make the scheduled job fail visibly rather than bump.
- **AC18** — A bot PR a person closed without merging for the current tag is not reopened.
- **AC19** — Where the `agent-toolkit` submodule is absent, `install/stow` prints a note and carries on instead of failing.

## Manual only

- **AC20** — After landing, running `git pull && git submodule update --init && install/stow` on the work machine leaves `pi --version`, Claude's `CLAUDE.local.md`, and the agy statusline and security hook working. No automated test can cover it: it needs the real machine and its real state.
- **AC21** — When agent-toolkit cuts a newer `toolkit-*` tag, the scheduled job opens the bot PR, `script-tests` runs on it and auto-merge lands it on master. No automated test can cover it: it needs the live GitHub repo setting, ruleset and a real new tag.

# agent-evals #595, #593: agent-toolkit submodule rollout

- **Status**: Accepted
- **Ticket**: agent-evals #595, agent-evals #593
- **PR**: [dotfiles#140](https://github.com/bcorey85/dotfiles/pull/140)
- **Date**: 2026-12-13
- **Reversibility**: two-way door — scripts and one workflow; the moved state stays where it lands, but nothing is deleted

## TL;DR

`install/stow` now carries a machine from the pre-#139 layout to the agent-toolkit submodule with no hand step.
It moves leftover untracked state across and removes stale links found from the toolkit's own package trees, reading
each link one hop only. A daily job moves the submodule pin to the newest weekly `toolkit-*` tag through an
auto-merge PR that a dispatched `script-tests` run gates.

## Problem

After dotfiles #139, a pull deleted the tracked files of `dotfiles/{claude,gemini,pi}` but left their ignored runtime
state behind. `~/.claude` and `~/.pi` relinked to submodule copies without it: pi went command-not-found, and Claude
lost `CLAUDE.local.md` and its logs. The old sweep was a hard-coded link list. It missed per-file links nested in real
dirs (`~/.gemini/statusline.sh`, `~/.gemini/config/hooks/claude-security-adapter.py`). Every rerun of `install/stow`
also failed, because host stow read toolkit links in `~/.local/lib` as its own package and tried to fold the dir.
Separately, nothing moved the pin, so toolkit pushes reached no machine.

## Decision

`install/toolkit-migrate` runs before the agy fold and the toolkit stow. It merges each old package dir into the
same path under `agent-toolkit/`: an absent target is moved whole, and an existing file is never overwritten unless it
is empty or only `{}`. It then removes links whose one-hop, lexically normalised target lies in an old package dir.
Candidate links come from the toolkit's tracked package paths, plus the direct entries of each mapped real dir. Stow
recreates those links. The host `scripts` package stows with `--no-folding`, in `install/stow` and `.githooks/post-merge`.
`.github/scripts/toolkit-pin-bump` uses `GITHUB_TOKEN`: one branch per tag, an auto-merge PR, then a
`workflow_dispatch` of `script-tests` on the bot branch. It builds the commit with a temp index, so the caller's HEAD
never moves.

## Alternatives rejected

- **Match stale links with `readlink -f`**: follows chains. It would delete `~/.local/bin/pi` (→ `~/.pi/agent/bin/pi`)
  through a stale `~/.pi`, and nothing recreates that link.
- **Scan all of `$HOME` for links**: slow on large homes. It would also rewrite tracked symlinks inside other dotfiles
  checkouts.
- **Retarget stale links with `ln -sfn`**: stow does not own the result, so the next `stow -R` conflicts on it.
- **`rsync --ignore-existing` or `stow --adopt` for the move**: rsync is not installed everywhere, and `--adopt`
  copies in the wrong direction.
- **A PAT so pushes trigger `script-tests` directly**: a broad long-lived credential in a public repo.

## Assumptions

- Valid while agent-toolkit tags are lightweight `toolkit-YYYY-Www` refs cut by `toolkit-release.yml`.
- Valid while a `workflow_dispatch` check run satisfies the ruleset's required `script-tests` check.
- Revisit if the repo setting "Allow GitHub Actions to create and approve pull requests" is turned off.
- Valid while `agent-toolkit` sits inside the host stow dir; that nesting is what makes `--no-folding` necessary.
- 2026-12-13 note: agent-toolkit tags are now semver `vMAJOR.MINOR.PATCH`, cut on demand, any number a week (user ruling 2026-12-13). `toolkit-pin-bump` picks the newest `vMAJOR.MINOR.PATCH` tag by version order, never picks a pre-release `v*` name or an old `toolkit-YYYY-Www` tag, and closes an open bot PR still pinning a weekly tag as superseded when a bump run opens its own PR or finds it already open.
- 2026-12-13 note: a GitHub App installation token replaces `GITHUB_TOKEN` for the bot (user ruling 2026-12-13, agent-evals #621); the PAT stays rejected. The `workflow_dispatch` assumption above was false: GitHub evaluates a workflow job's check for a pull request only when a `push`, `pull_request` or `pull_request_target` event started the run, so the dispatched `script-tests` run passed on the PR's exact head and still left the required check expected (dotfiles #144, #145, #147). `GITHUB_TOKEN` pushes start no `push` run. The App's push starts the normal `push` run of `script-tests`, so `toolkit-pin-bump` no longer dispatches one. `toolkit-pin.yml` fails while `TOOLKIT_PIN_APP_ID` or `TOOLKIT_PIN_APP_KEY` is unset, and the "Allow GitHub Actions to create and approve pull requests" setting no longer matters to the bot.

## Watch out for

- Kept conflicts stay in the old dirs, and the run only warns about them. They can hold credentials and must be merged by hand.
- `require_extra_approval_for_unattributed_changes` may block auto-merge on a bot PR; the first real bot PR shows it.
- README links into `agent-toolkit/docs/` dangle until the pin includes agent-toolkit PR #2.
- Old tracked `pi/.pi/agent/{keybindings,models,trust}.json` are deleted by the pull and not restored.
- A stale link at a path the toolkit no longer tracks, in a dir it no longer has, is not found.

# toolkit-release: one command to cut an agent-toolkit release and pull it

- **Status**: Accepted
- **Ticket**: bcorey85/agent-evals#635
- **PR**: [dotfiles#149](https://github.com/bcorey85/dotfiles/pull/149)
- **Date**: 2026-12-13
- **Reversibility**: two-way door — one user-run script and one README line; deleting them restores the four manual steps.

## TL;DR

`toolkit-release` on PATH cuts an agent-toolkit release, starts the dotfiles pin run for the new tag, waits for its PR to merge and runs `install/update`. It starts the pin run itself because the pin workflow otherwise runs only on its nightly cron. It is a user-run command, kept out of every Claude path.

## Problem

Bringing a new toolkit release to a machine took four manual steps: start `toolkit-release.yml` on agent-toolkit, wait for it, wait for the bot pin PR on dotfiles, then pull dotfiles and the submodule. The pin workflow (`.github/workflows/toolkit-pin.yml`) runs on a daily cron or a manual start, so after a release the pin PR could lag by up to a day unless someone started it by hand.

Claude cannot do these steps for the user: the bash-safety-gate's `gh_workflow_run` rule blocks Claude from starting workflow runs.

## Decision

`scripts/.local/bin/toolkit-release` (stowed into `~/.local/bin`) finds dotfiles by resolving its own symlink. It first checks that the agent-toolkit master tip has a passing `script-tests.yml` run, waits for one that is still going, and starts nothing without one. It then starts `toolkit-release.yml` with an optional `--bump`, waits until GitHub can read the run, watches it with `gh run watch`, and prints the new tag and notes. Then it starts `toolkit-pin.yml` with `tag=<new tag>`, watches that run, and polls the PR on `bot/toolkit-pin-<tag>` for up to 45 minutes. Once the PR merges it calls `install/update` and prints `git describe --tags` for agent-toolkit.

Every failure names the step and the next action. A watch that stops early is not a failed run: only a run that GitHub reports as completed without success is. When the pin run passes but no PR exists, the script stops at once instead of polling until the timeout, because the pin run opens the PR inside that run if it opens one at all.

## Alternatives rejected

- **`install/release` next to `install/update`** — the first draft. The user found it odd as a place for an everyday command. A PATH command works from any directory.
- **Wait for the nightly pin cron** — the brief only asked to wait for the pin PR. Without starting the pin run, the wait would almost always time out before the cron fires.
- **Have the release workflow start the dotfiles pin run** — that needs a cross-repo token in agent-toolkit. The user's own `gh` login already reaches both repos.

## Assumptions

- Valid while `gh workflow run` prints the created run's URL (gh 2.105 does). The script stops with a `gh run list` hint if it does not.
- Valid while toolkit-pin-bump names its branch `bot/toolkit-pin-<tag>` (`.github/scripts/toolkit-pin-bump:12`) and turns on auto-merge.
- Revisit if the pin PR's required checks routinely take longer than 45 minutes.

## Watch out for

- The branch prefix is copied in the script and in toolkit-pin-bump. Renaming one without the other makes the script report "no pin PR exists".
- Never wire the command into a hook, skill or agent. That would be a way around the bash-safety-gate's workflow-run block.
- A rerun after a failure past the release step starts a new release run. It fails if the master tip is already released, and it cuts a second release if master has moved on. The failure lines past that step point to `install/update` instead.

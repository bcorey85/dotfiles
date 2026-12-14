# agent-evals-621: The toolkit-pin bot opens its PRs as a GitHub App

- **Status**: Accepted
- **Ticket**: agent-evals #621
- **PR**: [dotfiles#148](https://github.com/bcorey85/dotfiles/pull/148)
- **Date**: 2026-12-13
- **Reversibility**: two-way door — one workflow step and two repo secrets; reverting `toolkit-pin.yml` restores the `GITHUB_TOKEN` bot.

## TL;DR

The toolkit-pin bot pushed and opened PRs with `GITHUB_TOKEN`, so no `script-tests` run that counts for a PR ever started, and every pin PR needed an `--admin` merge. It now uses an installation token from a dedicated GitHub App, whose push starts the normal `push` run of `script-tests`. The `workflow_dispatch` of `script-tests` is gone.

## Problem

`GITHUB_TOKEN` pushes and PRs start no `push` or `pull_request` run. GitHub evaluates a workflow job's check for a PR only when one of those events (or `pull_request_target`) started the run. The bump script's dispatched `script-tests` run passed on the exact head of dotfiles #144, #145 and #147. None of those PRs listed it in their check rollup, so the master ruleset's required `script-tests` check (integration 15368) stayed expected.

## Decision

`.github/workflows/toolkit-pin.yml` first fails with one `::error::` line naming any unset `TOOLKIT_PIN_APP_ID` or `TOOLKIT_PIN_APP_KEY` secret. It then mints a token with `actions/create-github-app-token` (pinned by SHA, v3.4.0) scoped to contents and pull-requests write, and hands it to checkout and `GH_TOKEN`. The workflow's own `GITHUB_TOKEN` drops to `contents: read`.

`.github/scripts/toolkit-pin-bump` no longer dispatches `script-tests` or looks for a run on the head. The App's branch push starts the existing `push` trigger (`branches-ignore: master`), the same run that owner-pushed branches use. No `pull_request` trigger was added.

## Alternatives rejected

- **A personal access token** — a broad, long-lived credential in a public repo; the rollout decision doc already rejected it.
- **A ruleset bypass actor for the bot** — `github-actions[bot]` cannot be scoped to this one workflow, so any Actions job could merge past the required check.
- **Drop `require_extra_approval_for_unattributed_changes`** — it would not fix the block: the required check was still never met.
- **Land each pin PR by hand as the owner** — that keeps the hand step the ticket set out to remove.

## Assumptions

- Valid while the master ruleset requires `script-tests` from integration 15368 and zero approving reviews.
- Valid while `script-tests.yml` runs on `push` to every non-master branch.
- Valid while GitHub scopes the unattributed-changes extra approval to Copilot and shared automations, and the rule has no effect at zero required approvals.
- Revisit if the App's private key is rotated or the App is uninstalled from dotfiles: the job then fails at the mint step.

## Watch out for

- The commit author stays `github-actions[bot]` while the App pushes it; triggers follow the pusher, so this changes no run.
- A bot PR opened earlier with `GITHUB_TOKEN` would still have no counting run; none was open at the change.
- The live proof (a pin PR merging with no hand step) comes only after the user creates the App and adds both secrets.

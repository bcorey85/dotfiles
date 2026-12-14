# Toolkit rollout: stow migration, pin bump, submodule worktrees, doc links

> Ticket: ./00-ticket.md (agent-evals #595, #593, plus the orchestrator's additions in 03-decisions.md block 12)
> Research: ./02-research.md (goal-blind, produced before design began)
> Decisions: ./03-decisions.md (the design-resolution ledger)
> Date: 2026-12-13

<!-- Source precedence: on anything concrete, THIS file wins over the ledger (which records why, not what). A disagreement between them is a spec bug — report it. -->

## Summary

This plan has four independent slices.

- **Stow migration.** A new `install/toolkit-migrate` moves leftover untracked state from the removed
  `dotfiles/{claude,gemini,pi}` package dirs into the same paths under `agent-toolkit/`. It never overwrites a file
  already there, except a trivial `{}` or empty target. It then removes stale links into the removed dirs, found from
  the toolkit package trees. `install/stow` calls it before agy-settings-fold and the toolkit stow, and it replaces
  the hard-coded sweep.
- **Pin bump.** A daily `toolkit-pin.yml` job runs `.github/scripts/toolkit-pin-bump`. It moves the `agent-toolkit`
  gitlink to the newest `toolkit-YYYY-Www` tag through a bot PR that has auto-merge on and is gated by a dispatched
  `script-tests` run.
- **Submodule worktrees.** `herdr-worktree` accepts a submodule checkout as its main checkout.
- **Doc links.** The dotfiles copies of the two docs that moved to agent-toolkit are deleted, and the README links
  point at their new place.

## Phase Status

- [x] Phase 1: Toolkit state migration in install/stow (risk: high)
- [ ] Phase 2: Toolkit pin bump job (risk: high)
- [ ] Phase 3: herdr-worktree from a submodule checkout (risk: low)
- [ ] Phase 4: Docs moved to agent-toolkit, links repointed (risk: low)
- [ ] Phase 5: Close pass — /close-branch review, full check and criteria through the review loop, recap (risk: high)

## Decisions

1. Stale-link scan scope: candidates come from the toolkit package trees mapped into `$HOME`, plus the direct entries
   of each mapped real dir. This replaces the hard-coded list.
2. Stale-link match: one hop only, absolute and lexically normalized. A target under `$DOTFILES_DIR/{claude,gemini,pi}`
   is stale. A target under `$DOTFILES_DIR/scripts` is stale only when it is dangling. Stale links are removed, and
   toolkit stow recreates them. Trade-off: a hand-made link into an old dir is removed and printed.
3. State move: a recursive merge. When the target is absent, `mv` the entry whole. When both are dirs, recurse. Then
   `rmdir` empty dirs bottom-up. A package that dotfiles still tracks is skipped.
4. Conflict rule: no-clobber, except that a target which is 0 bytes or only `{}` loses to a non-trivial source. A
   conflicting source stays, gets one info line, and does not fail the run.
5. `__pycache__` dirs in the old trees are deleted before the move.
6. Step order: state move → stale-link sweep → agy-settings-fold → toolkit stow.
7. The migration lives in a new `install/toolkit-migrate`, which `install/stow` calls.
8. The pin-bump logic lives in `.github/scripts/toolkit-pin-bump` (bash), with `--dry-run`, `--tag`, `--remote` and
   `--base`.
9. Token: `GITHUB_TOKEN`, then a dispatch of `script-tests` on the bot branch. Trade-off: the user must turn on "Allow
   GitHub Actions to create and approve pull requests" (an open ask).
10. Cadence: a daily cron plus `workflow_dispatch` with `tag` and `dry_run` inputs.
11. One bot branch per tag. A rerun with an open PR for the same tag only re-requests auto-merge and dispatches when
    needed. Older bot PRs are closed with a comment.
12. Orchestrator additions (2026-12-13): `herdr-worktree` works from a submodule checkout, and the docs moved to
    agent-toolkit.
13. A submodule's worktree goes to `<superproject parent>/<submodule name>-<suffix>`.
14. The doc links point at `agent-toolkit/docs/...`. Trade-off: they dangle until the pin includes agent-toolkit PR #2.

Design gaps 1-6 are ruled in 03-decisions.md, and they are written into the phases below.

## Approaches Considered and Not Taken

- Scanning all of `$HOME` with `find -type l`: slow on large homes, and it would rewrite tracked symlinks inside other
  dotfiles checkouts.
- Moving state with `stow --adopt` or `rsync --ignore-existing --remove-source-files`: `--adopt` copies in the wrong
  direction, and rsync is not on every platform.
- A PAT secret so that pushes trigger script-tests directly: it puts a broad long-lived credential in a public repo and
  makes the bot PR look user-authored.

## Domain Language

None: the glossary (`docs/glossary.md`) defines no term these changes touch. They use plain words: pin, tag, link,
state, worktree.

## Constraints

- Everything must work on WSL, Ubuntu, macOS and Arch. Use bash and the coreutils features shared by GNU and BSD.
  Never use rsync (Arch-only in deps), `realpath -m`/`-s` (absent on macOS), or `mv -n`/`cp -n` (their exit status
  differs across coreutils versions). Shipped scripts carry no python. (declared-only, from `install/deps` and
  coreutils release notes)
- `install/stow` runs host packages with stow dir = the repo root and target = the repo's parent (no `-t`), and runs
  the toolkit with `-t "$HOME"` (`install/stow:108-109,159`). A synthetic-HOME run must put the repo at
  `$HOME/dotfiles`. (exercised: read in research §3)
- Stow 2.4.1 treats a link it does not own as a conflict. Its `-R` unstow removes dangling links it owns.
  (exercised: Stow.pm, research §3)
- `readlink -f` follows the whole chain. On this machine `~/.local/bin/pi` is an absolute link to
  `~/.pi/agent/bin/pi`, so a `-f` match through an old `~/.pi` would delete it. (exercised: architect read the link
  layout)
- After `git pull` on a pre-#139 machine, git deletes the tracked files of `dotfiles/{claude,gemini,pi}`. Ignored
  runtime files stay, by the old `.gitignore` rules. (exercised: `git show 551dd35f7^:.gitignore`)
- The #508 release-label writer `append-jsonl-row --toolkit-version` reads tags from the submodule checkout. It prints
  `toolkit-2026-W50`, exact=true, for pin 9f081042, so it needs no fix. (exercised: run on 2026-12-13)
- `main-checkout.bash`: for a submodule, `git worktree list --porcelain` lists the submodule's git dir
  (`.git/modules/<name>`) as its first entry, and that dir is not a work tree. (exercised:
  `git -C agent-toolkit worktree list --porcelain` in this worktree)
- No edits to `settings.json` or any CLAUDE.md. Never touch the real `~/.claude`, `~/.pi` or `~/.gemini`.
- `install/stow`, `.github/workflows/` and `tests/*` are protected paths. The orchestrating session lands the branch
  with `land_lane.py`.
- Add a test only for a likely work-losing bug that no existing test catches.
- From 03-decisions Direction & Constraints, the lane brief's done-whens:
  - #595: a single `install/stow` on a pre-#139 machine leaves `pi`, Claude's local state and every agy link working;
    an empty `{}` auth.json does not win over the real one; a second run changes nothing. Shown in a synthetic HOME.
  - #593: a dry run on the current state reports no change, and a run against a newer test tag opens a PR.

## External Contracts

- **GitHub Actions `GITHUB_TOKEN`**:
  - Events it causes start no workflow, except `workflow_dispatch` and `repository_dispatch`. (declared-only: GitHub
    docs) The plan relies on a dispatch to put the required `script-tests` check on the bot head. The Phase 2 CI and
    Human-only checks run the real job before the rollout counts as done.
  - It can create PRs only when the repo setting "Allow GitHub Actions to create and approve pull requests" is on.
    Today `can_approve_pull_request_reviews=false` (exercised: `gh api .../actions/permissions/workflow`). If it stays
    off, `gh pr create` fails and the run goes red.
- **dotfiles ruleset `master`** (exercised: `gh api .../rulesets/21839551`): required check `script-tests`,
  strict=false, 0 approvals, `require_extra_approval_for_unattributed_changes: true` (what that does to a bot PR is
  unknown; the Phase 2 Human-only check settles it). `allow_auto_merge=true`.
- **Check-run attachment**: a check run from a `workflow_dispatch` on a branch attaches to that branch's head sha, which
  satisfies a required status check on a PR with that head. (declared-only: GitHub docs; settled by the Phase 2
  Human-only check)
- **agent-toolkit tags**: `toolkit-release.yml` writes lightweight tags `toolkit-%G-W%V`, at most one per ISO week,
  on a green master dispatch. (exercised: workflow read, and tag `toolkit-2026-W50` → 9f081042 exists)
- **Stow ownership**: a link made with `ln -s` outside stow makes the next `stow -R` conflict. So stale links are
  removed and stow recreates them, never retargeted. (exercised: Stow.pm 537-550)

## Approach

- **Migration**: a standalone bash script with the install `print_*` convention. `install/stow` collects its failure
  into `FAILED` like a package. The test and the demo drive it in a synthetic HOME.
- **Pin bump**: a bash script that knows dotfiles' gitlink path. The workflow is a thin wrapper that passes inputs
  through `env:`, never interpolated into `run:`.
- **Submodule worktrees**: one private helper in `main-checkout.bash`, used by both `worktree_repo_root_of` and
  `main_checkout_of`, plus a placement tweak in `herdr-worktree`.
- **Docs**: delete the two files and edit README links.

### CLI and workflow contracts

**`install/toolkit-migrate`** (no arguments)
- It reads `HOME`. `DOTFILES_DIR` comes from the script's own path, and `TOOLKIT_DIR` is `$DOTFILES_DIR/agent-toolkit`.
- Exit codes:
  - 0: done or nothing to do, kept conflicts included. Also 0, with an info line, when `$TOOLKIT_DIR/.git` is absent.
  - 1: an `mv`, `rm` or `rmdir` failed.
- Output, one line each:
  - `print_info` for each moved top-level entry, each replaced trivial target, each kept conflict
    (`kept <src>: <dst> already exists`) and each removed stale link (`removed stale link <path> -> <raw target>`);
  - a closing summary line: `print_success` when nothing was kept, otherwise a `print_error`-styled warning naming the
    count of kept conflicts and the old dir to check by hand (they can hold credentials). The exit code stays 0.

**`.github/scripts/toolkit-pin-bump [--dry-run] [--tag <name>] [--remote <url>] [--base <branch>]`**
- Defaults:
  - `--remote`: `git config -f .gitmodules submodule.agent-toolkit.url`.
  - `--base`: `master`.
  - `--tag`: the newest remote tag matching `^toolkit-[0-9]{4}-W[0-9]{2}$`. A `--tag` that does not match exits 2
    before any network call.
- It acts on the repo that holds the current directory (`git rev-parse --show-toplevel`), never on the repo that
  holds the script file.
- With no flag given, it reads `TAG` and `DRY_RUN` from the environment. A non-empty `TAG` means `--tag "$TAG"`.
  `DRY_RUN` set to exactly `true` means `--dry-run`; any other value, `false` included, means a real run. Flags win
  over the environment.
- The current pin is `git rev-parse HEAD:agent-toolkit`.
- The first stdout line is one of:
  - `no change: agent-toolkit pin <sha12> is at <tag>` (exit 0)
  - `no change: agent-toolkit pin <sha12> is ahead of <tag>` (exit 0)
  - `no change: open PR #<n> already pins <tag>` (exit 0; it re-requests auto-merge, and dispatches script-tests only
    when the PR head has no run)
  - `no change: PR for <tag> was closed without merging; skipping` (exit 0)
  - `bump: agent-toolkit <old12> -> <new12> (<tag>)`, then one line per action: `pushed <branch>`, `opened PR #n`,
    `auto-merge on`, `dispatched script-tests`, `closed superseded PR #m`.
- `--dry-run` prefixes each action line with `would ` and makes no push and no `gh` call.
- Exit 1 when the tag is not on the remote, the pin is not in the fetched history, the pin and tag diverged, or a git
  or gh call fails.

**`.github/workflows/toolkit-pin.yml`**
- Triggers: `schedule` cron `23 7 * * *`, and `workflow_dispatch` with inputs `tag` (string, default `''`) and
  `dry_run` (boolean, default `false`).
- Permissions: `contents: write`, `pull-requests: write`, `actions: write`. `concurrency: toolkit-pin`, no cancel.
- One job:
  - checkout at the SHA pinned in `script-tests.yml:33`, with `ref: ${{ github.event.repository.default_branch }}`,
    `submodules: false` and persisted credentials;
  - run the script with `GH_TOKEN: ${{ github.token }}`, inputs passed as `TAG` and `DRY_RUN` env, and no flags.
- The bot branch is `bot/toolkit-pin-<tag>`. The commit is authored by
  `github-actions[bot] <41898282+github-actions[bot]@users.noreply.github.com>` with message
  `chore: pin agent-toolkit to <tag>`.

## Dependencies

- No new packages. It uses `git`, `gh` (in CI, on the runner), `stow` and `find`, all already used.
- Internal: `scripts/.local/lib/main-checkout.bash`, `tests/scripts/stubs.py` (`add_submodule`, `write_stub`),
  `tests/scripts/herdr_worktree_fixture.py`, and the synthetic-HOME shape of `tests/scripts/test_post_merge_hook.py:27-63`.

## Reuse Map

- New `install/toolkit-migrate`: no existing unit moves a tree no-clobber. The existing `mv` lines are single-target backups. Searched: `rg -n '^\s*mv ' install scripts/.local/lib` → 9 hits.
- New lexical path normalizer, a function inside `install/toolkit-migrate`: nothing in bash normalizes a path without following links. Searched: `rg -n -e 'normali[sz]e.*path|lexical' --glob '!docs/plans/**' --glob '!agent-toolkit/**' .` → 1 hit (nvim Lua `vim.fs.normalize`).
- New `.github/scripts/toolkit-pin-bump`: nothing moves a gitlink. Searched: `rg -n 'update-index --cacheinfo' --glob '!docs/plans/**' --glob '!agent-toolkit/**' .` → 0 hits.
- New `.github/workflows/toolkit-pin.yml`: nothing reads remote release tags. Searched: `rg -n 'ls-remote --tags' --glob '!docs/plans/**' --glob '!agent-toolkit/**' .` → 0 hits.
- New submodule git-dir helper in `main-checkout.bash`: nothing reads `core.worktree`. Searched: `rg -n 'show-superproject-working-tree|core\.worktree' scripts tests .githooks` → 0 hits.
- Reused: the `print_*` helpers and the `FAILED` pattern (`install/stow:10-12,104-117,170-174`); the shape of `hunk_remove_repo_link` (`scripts/.local/lib/hunk-extensions.bash:13`), as a pattern only, since it uses `-f`; `agy-settings-fold`, unchanged; the tag regex literal from `append-jsonl-row`.

## Implementation Plan

### Phase 1: Toolkit state migration in install/stow

#### Overview

On a pre-#139 machine, after `git pull && git submodule update --init`, one `install/stow` leaves `pi`, Claude's
local state and every agy link working with no hand step. A second run changes nothing.

#### Changes Required

##### 1. Migration script

**File**: `install/toolkit-migrate` (new, mode 755, `#!/bin/bash`, `set -e`, the three `print_*` helpers)

Step A: state move, for each `pkg` in `claude gemini pi`, with `src=$DOTFILES_DIR/$pkg` and `dst=$TOOLKIT_DIR/$pkg`.
- Skip when `src` is not a real dir.
- Skip with one info line when `git -C "$DOTFILES_DIR" ls-files -- "$pkg"` prints anything. That is a pre-pull
  checkout, and tracked files are never moved. A package skipped here is skipped in Step B too, so its links are
  never swept away from state that did not move.
- Delete `__pycache__` dirs under `src`: `find "$src" -type d -name __pycache__ -prune -exec rm -rf {} +`. Never `-L`.
- Merge recursively. For each entry, dotfiles included:
  - Target absent (`! -e && ! -L`): `mkdir -p` the parent, then `mv` the entry whole, whether file, dir or symlink.
  - Both real dirs, neither a symlink: recurse.
  - Both regular files, target trivial and source not: `mv -f` the source over the target. Trivial means 0 bytes, or
    16 bytes or fewer that read `{}` after spaces, tabs, CR and LF are removed.
  - Anything else: a kept conflict. Print one info line and leave the source in place.
- Remove empty dirs bottom-up: `find "$src" -depth -type d -empty -exec rmdir {} \;`. Never `rm -rf` user state.

Step B: stale-link sweep.
- Candidates: for `pkg` in `claude gemini pi scripts`, map each path from `git -C "$TOOLKIT_DIR" ls-files -- "$pkg"`
  to `$HOME/<path without the pkg/ prefix>`. Walk each mapped path's components down from `$HOME`:
  - the first symlink found is a candidate, and the walk stops there;
  - each real dir adds its direct entries as candidates.
  - Deduplicate the list.
- Stale test, one hop only:
  1. Take `raw=$(readlink "$l")` and make it absolute against `dirname "$l"`.
  2. Normalize lexically: drop `.` and empty parts, pop on `..`.
  3. The link is stale when the result is `$D/claude`, `$D/gemini` or `$D/pi`, or lies under one of them. It is also
     stale when the result lies under `$D/scripts/` and `[ ! -e "$l" ]`.
  4. `$D` is checked as both `$DOTFILES_DIR` and `$(cd -P "$DOTFILES_DIR" && pwd)`.
- `rm -f` each stale link and print it. Never use `readlink -f`.

##### 2. install/stow wiring

**File**: `install/stow`
- Delete the hard-coded sweep (the `old_link` loop, lines 132-156).
- In the toolkit block, keep the filter config, then run:
  1. `"$DOTFILES_DIR/install/toolkit-migrate"`. On failure, append `toolkit-migrate` to `FAILED` and skip steps 2
     and 3.
  2. `agy-settings-fold`, moved here from line 130.
  3. The toolkit stow loop, unchanged.
- Add an `else` branch to the `if [ -e "$TOOLKIT_DIR/.git" ]` block that prints one `print_info` line: agent-toolkit
  is not checked out, so the toolkit migration and stow are skipped, and `git submodule update --init` fixes it. The
  run carries on.
- Everything else stays the same, including the `setup:50` interface.

##### 3. Test (lost state, a `{}` target that wins, pi deleted)

**File**: `tests/scripts/test_toolkit_migrate.py` (new). One method:
`test_a_pre_cutover_home_keeps_its_state_and_links_and_a_second_run_changes_nothing`. It runs the real
`install/toolkit-migrate`, copied into the fixture repo.

Fixture: a temp HOME shaped like `test_post_merge_hook.py:27-63`.
- `$HOME/dotfiles` is a git repo that tracks nothing under `claude/`, `gemini/` or `pi/`.
- `$HOME/dotfiles/agent-toolkit` is a git repo tracking `claude/.claude/CLAUDE.md`, `gemini/.gemini/statusline.sh`,
  `gemini/.gemini/config/hooks/claude-security-adapter.py` and `pi/.pi/agent/settings.json`. It also has an untracked
  `pi/.pi/agent/auth.json` holding `{}\n` and an untracked real `claude/.claude/history.jsonl`.
- The old dirs hold:
  - `claude/.claude/`: `CLAUDE.local.md`, `projects/p/s.jsonl`, `history.jsonl`, `scripts/__pycache__/x.pyc`;
  - `pi/.pi/agent/`: `auth.json` (real JSON), `bin/pi` (executable).
- Home links:
  - `~/.claude → dotfiles/claude/.claude`
  - `~/.pi → dotfiles/pi/.pi`
  - `~/.gemini/statusline.sh` (dangling into `dotfiles/gemini`)
  - `~/.gemini/config/hooks/claude-security-adapter.py` (dangling), where `hooks` is a real dir
  - `~/.local/bin/pi → $HOME/.pi/agent/bin/pi` (absolute)
  - `~/.local/bin/host-tool → ../../dotfiles/scripts/.local/bin/host-tool`, where that host file exists and is
    tracked in the fixture dotfiles repo (a resolving link into `dotfiles/scripts`)
- The script runs with only `HOME` and `PATH`. The fixture's own `git commit` calls set `GIT_AUTHOR_*`,
  `GIT_COMMITTER_*` and `GIT_CONFIG_GLOBAL`, as `test_post_merge_hook.py:31-40` does.

Asserts:
- exit 0;
- `CLAUDE.local.md` and `projects/p/s.jsonl` are under `agent-toolkit/claude/.claude/`;
- the toolkit `auth.json` holds the real JSON;
- the old `history.jsonl` is still in the old dir, and the toolkit copy is unchanged;
- no `__pycache__` is left in the old dir;
- the four stale links are gone; `~/.local/bin/pi` and `~/.local/bin/host-tool` are unchanged;
- a HOME snapshot (path, type, link text, content hash) is equal before and after a second run, which also exits 0.

Tests to run unchanged: `tests/scripts/test_post_merge_hook.py`, `tests/scripts/test_check_script_links.py`.

##### 4. Synthetic-HOME demonstration of the full install/stow

**File**: `docs/plans/toolkit-rollout-1213/demo-synthetic-home.sh` (new, plan folder only). It runs after the Phase 1
commit. It clones the worktree's committed HEAD, and refuses to run while `git status --porcelain install` in the
worktree prints anything. Everything runs under one `mktemp -d` root `$T`, with `HOME=$T/home`, and the script refuses
to run unless `$HOME` is under `$T`.
1. Clone this worktree's HEAD to `$HOME/dotfiles`, record that sha, and check out `551dd35f7^`.
2. Put a stub `systemctl` (exit 0) first on `PATH`. Create real `$HOME/.local/bin` and `$HOME/.local/lib` dirs, as a
   real machine has, so stow never folds `~/.local` into one link.
3. Run the old `install/stow` to build the pre-#139 links.
4. Seed old-dir runtime state as in the test, plus `~/.local/bin/pi`.
5. Check out the recorded sha.
6. Point `submodule.agent-toolkit.url` at this worktree's `agent-toolkit`, then run
   `git -c protocol.file.allow=always submodule update --init`.
7. Run the new `install/stow`.
8. Assert:
   - `$HOME/.local/bin/pi` runs;
   - `$HOME/.claude/CLAUDE.local.md` is readable;
   - `find -L "$HOME/.gemini" -type l` prints nothing;
   - no file is left under `$HOME/dotfiles/{claude,gemini,pi}`.
9. Run `install/stow` again. The `$HOME` tree snapshot and `git -C agent-toolkit status --porcelain` must be identical
   to the first run's.

#### Success Criteria

#### Automated Verification:

- [ ] The migration test passes — `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/scripts/test_toolkit_migrate.py`
- [ ] The post-merge hook tests still pass — `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/scripts/test_post_merge_hook.py`
- [ ] Lint is clean on the new test — `bash tests/lint.sh tests/scripts/test_toolkit_migrate.py`
- [ ] The migration script parses — `bash -n install/toolkit-migrate`
- [ ] The hard-coded sweep, which matched with `readlink -f`, is gone: no match — `rg -n 'readlink -f' install/stow`
- [ ] No non-portable or chain-following calls in the migration: no match — `rg -n 'mv -n|cp -n|realpath|readlink -f' install/toolkit-migrate`
- [ ] **Agent-run**: the synthetic-HOME full install/stow passes every assertion, and the second run's snapshot equals the first — `bash docs/plans/toolkit-rollout-1213/demo-synthetic-home.sh`

#### Manual Verification:

- [ ] Human-only: on the work machine, after landing, run `git pull && git submodule update --init && install/stow <platform>`. Then `pi --version` runs, Claude loads `CLAUDE.local.md`, and the agy statusline and security hook work.

---

### Phase 2: Toolkit pin bump job

#### Overview

A daily job moves the `agent-toolkit` pin to the newest weekly tag through a bot PR. The PR has auto-merge on, and a
dispatched `script-tests` run gates it.

#### Changes Required

##### 1. Bump script

**File**: `.github/scripts/toolkit-pin-bump` (new, mode 755, `set -euo pipefail`)
1. Resolve the tag:
   - newest: `git ls-remote --tags --refs "$remote" 'refs/tags/toolkit-*'`, filtered by the regex,
     `LC_ALL=C sort`, last line;
   - or `--tag`, checked against the regex.
   - Peel it with `git ls-remote "$remote" "refs/tags/$tag" "refs/tags/$tag^{}"`, preferring the peeled line.
2. Pin equal to the tag commit: print the `is at` line and exit 0.
3. Check ancestry in a `mktemp -d` bare repo, removed by `trap`. Fetch blobless:
   `git fetch -q --filter=blob:none "$remote" "refs/tags/$tag:refs/tags/$tag" "+refs/heads/*:refs/remotes/r/*"`.
   - Pin missing: exit 1.
   - Pin is an ancestor of the tag: bump.
   - Tag is an ancestor of the pin: print `is ahead of` and exit 0.
   - Otherwise: exit 1.
4. `--dry-run`: print the `would …` plan and exit 0.
5. Existing PRs, from `gh pr list --state all --json number,state,headRefName,author`, keeping only heads
   `bot/toolkit-pin-toolkit-*`:
   - Open PR for this tag's branch: `gh pr merge <n> --auto --merge`. Dispatch script-tests only when no run from
     `gh run list --workflow script-tests.yml --branch <br> --json headSha` matches the branch head. Then exit 0.
   - Closed, unmerged PR for this branch: print the `skipping` line and exit 0.
6. If `origin` already has the branch, reuse it. Otherwise build the commit without touching the caller's HEAD, index
   or work tree:
   - with `GIT_INDEX_FILE` set to a temp file, run `git read-tree HEAD`, then
     `git update-index --cacheinfo 160000,<sha>,agent-toolkit`, then `git write-tree`;
   - make the commit with `git commit-tree <tree> -p HEAD` under the bot identity;
   - push it with `git push origin <commit>:refs/heads/<br>`.
   After a run, `HEAD:agent-toolkit` still holds the old pin, so a rerun reaches the open-PR check in step 5.
7. Open the PR and gate it:
   - `gh pr create --base "$base" --head <br> --title "chore: pin agent-toolkit to <tag>"`, with a body naming the
     old and new sha and the compare URL;
   - `gh pr merge <br> --auto --merge`;
   - dispatch `script-tests.yml` on `<br>` with `gh workflow run`.
8. Close each open bot PR whose tag sorts lower than `<tag>`:
   `gh pr close <n> --comment "Superseded by #<new>" --delete-branch`. Never close a PR for the same or a newer tag.

##### 2. Workflow

**File**: `.github/workflows/toolkit-pin.yml` (new), as in Approach → CLI and workflow contracts.

##### 3. Stub-gh demonstration

**File**: `docs/plans/toolkit-rollout-1213/demo-pin-bump.sh` (new, plan folder only). Under `mktemp -d` `$T`:
1. Bare-clone this repo to `$T/dotfiles.git`, clone that to `$T/dot`, and check out this branch.
2. Bare-clone `agent-toolkit` to `$T/toolkit.git`.
3. Add one commit on its master, tag it `toolkit-2026-W51`, and push both.
4. Write a stub `gh` that logs its argv to `$T/gh.log` and answers:
   - `[]` to `pr list` and `run list`;
   - `https://github.com/x/y/pull/1` to `pr create`.
5. With the current directory `$T/dot`, run this worktree's `.github/scripts/toolkit-pin-bump --remote $T/toolkit.git`,
   with the stub first on `PATH`. The script acts on `$T/dot`, whose `origin` is `$T/dotfiles.git`, so nothing reaches
   GitHub.
6. Assert:
   - stdout starts with `bump:`;
   - `$T/dotfiles.git` has `refs/heads/bot/toolkit-pin-toolkit-2026-W51`, whose `agent-toolkit` gitlink is the W51
     commit;
   - `gh.log` holds `pr create`, then `pr merge … --auto --merge`, then the script-tests dispatch on that branch.
7. Assert that `$T/dot`'s HEAD and `git status --porcelain` did not change.
8. Rerun with the stub's `pr list` returning that open PR. Assert the `already pins` line and no new push.
9. Rerun that command with `DRY_RUN=false` in the env and the open-PR stub still active. Assert it ran for real: the
   first line is the `already pins` line, with no `would ` prefix.

No test file for this phase: a wrong bump is caught by the required check on the bot PR, and the backwards case exits
1 by construction.

#### Success Criteria

#### Automated Verification:

- [ ] The script parses — `bash -n .github/scripts/toolkit-pin-bump`
- [ ] **Agent-run**: a dry run on the current state prints a first line starting `no change: agent-toolkit pin 9f0810426` and ending `is at toolkit-2026-W50`, and exits 0 — `.github/scripts/toolkit-pin-bump --dry-run`
- [ ] Workflow inputs never reach `run:` through interpolation: no match — `rg -n 'run:.*\$\{\{ *(inputs|github\.event\.inputs)' .github/workflows/toolkit-pin.yml`
- [ ] **Agent-run**: against a local bare toolkit with a newer `toolkit-2026-W51` and a stub `gh`, the script pushes the bot branch with the right gitlink, logs the PR-create, auto-merge and dispatch calls, and the rerun is a no-op — `bash docs/plans/toolkit-rollout-1213/demo-pin-bump.sh`
- [ ] **Agent-run**: the #508 release-label writer reads the submodule's tags and prints `"toolkit_release":"toolkit-2026-W50"` with `"toolkit_release_exact":true` — `agent-toolkit/claude/.claude/scripts/telemetry/append-jsonl-row --toolkit-version`
- [ ] **CI-verified**: after landing, GitHub lists `toolkit-pin` with no parse error, and one dispatched run with `dry_run=true` prints `no change: … is at toolkit-2026-W50`.

#### Manual Verification:

- [ ] Human-only, once the user turns on "Allow GitHub Actions to create and approve pull requests": when agent-toolkit cuts `toolkit-2026-W51`, the next run opens `bot/toolkit-pin-toolkit-2026-W51`, `script-tests` runs on its head, and auto-merge lands it. `git -C ~/dotfiles ls-tree master agent-toolkit` then shows the W51 commit. The same run shows whether `require_extra_approval_for_unattributed_changes` blocks a bot PR.

---

### Phase 3: herdr-worktree from a submodule checkout

#### Overview

`herdr-worktree` run inside `~/dotfiles/agent-toolkit` creates `~/agent-toolkit-<suffix>`. Normal, bare-layout,
linked-worktree and separate-git-dir behavior is unchanged.

#### Changes Required

##### 1. Main-checkout resolution

**File**: `scripts/.local/lib/main-checkout.bash`
- `main_checkout_of` has no caller: `rg -n 'main_checkout_of' scripts .githooks tests` finds only its definition and
  comments. Delete it and its header comment. Add one private helper, used by `worktree_repo_root_of`. Given the first `worktree`
  entry:
  - when it is a dir where `git --git-dir="$entry" config core.worktree` prints a value, return
    `(cd -P "$entry" && cd -P "$value" && pwd)`;
  - otherwise return the entry unchanged.
- The existing `is_worktree_top` check runs on the result, so a separate-git-dir repo, which has no `core.worktree`,
  still refuses.

##### 2. Worktree placement

**File**: `scripts/.local/bin/herdr-worktree`
- In the non-bare branch (lines 322-329): when `git -C "$main_checkout" rev-parse --show-superproject-working-tree`
  prints a path, set `worktree_parent` to that path's parent dir. `repo` stays `basename "$main_checkout"`.
- The worktree is then `<superproject parent>/<submodule>-<suffix>`, labelled with its basename.

##### 3. herdr-lane-resume and prune check (read only)

**File**: `scripts/.local/bin/herdr-lane-resume`
- No edit expected. `entryless_close` (`:373`) passes `main_checkout` to `close_and_remove` and `prune_when_asked`
  (`:381-382`). Both run `herdr-worktree-prune` inside it, which now means inside the submodule checkout.
- `herdr-worktree-prune:261` takes the main tree from `list_worktrees(None)[0]`
  (`scripts/.local/lib/worktree_git.py:162`). For a submodule, that is the git dir. `git -C <git dir> worktree remove`
  and ref reads both work there, so prune stays unchanged. Its existing tests run unchanged, and the Human-only close
  step checks it on a real submodule. If that step fails, it is a Plan Deviation.

##### 4. Test (blocked flow: lanes from agent-toolkit)

**File**: `tests/scripts/test_herdr_worktree.py`. Add
`test_a_run_from_a_submodule_checkout_creates_the_worktree_beside_the_superproject`.
- Add a submodule to the fixture's main checkout with `add_submodule`, passing a `run_git` that sets an identity.
- Run herdr-worktree inside `main_checkout/subm` with `fix/new-thing`.
- Assert exit 0, herdr's `--path` equal to `self.root / "subm-new-thing"`, `--label` equal to `subm-new-thing`, and
  `--cwd` equal to the submodule checkout.

Tests to run unchanged: `test_herdr_worktree.py` (separate-git-dir refusal and bare layout),
`test_herdr_lane_resume.py`, `test_herdr_worktree_base.py`, `test_herdr_worktree_lane_start.py`,
`test_post_merge_hook.py`.

#### Success Criteria

#### Automated Verification:

- [ ] The herdr-worktree tests pass, the new submodule test included — `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/scripts/test_herdr_worktree.py`
- [ ] The lane-resume tests still pass — `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/scripts/test_herdr_lane_resume.py`
- [ ] The base tests still pass — `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/scripts/test_herdr_worktree_base.py`
- [ ] The lane-start tests still pass — `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/scripts/test_herdr_worktree_lane_start.py`
- [ ] The prune tests still pass — `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/scripts/test_herdr_worktree_prune.py`
- [ ] The post-merge hook tests, which source `main-checkout.bash`, still pass — `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/scripts/test_post_merge_hook.py`
- [ ] Lint is clean — `bash tests/lint.sh tests/scripts/test_herdr_worktree.py`

#### Manual Verification:

- [ ] Human-only: in `~/dotfiles/agent-toolkit`, run `herdr-worktree fix/probe`. A herdr workspace opens on `~/agent-toolkit-probe`. Close it afterwards with `herdr-lane-resume --close agent-toolkit-probe`.

---

### Phase 4: Docs moved to agent-toolkit, links repointed

#### Changes Required

**Files**: `docs/agent-evals.md` (deleted), `docs/improvement-loop.md` (deleted), `README.md`
- The two doc links on `README.md:12` point to `agent-toolkit/docs/agent-evals.md` and
  `agent-toolkit/docs/improvement-loop.md`.
- The `ticket lifecycle` link on the same line points to `agent-toolkit/claude/.claude/README.md`.

#### Success Criteria

#### Automated Verification:

- [ ] The first old doc is gone — `test ! -e docs/agent-evals.md`
- [ ] The second old doc is gone — `test ! -e docs/improvement-loop.md`
- [ ] No link to the old paths remains: no match — `rg -n '\]\((\.\./)?(docs/agent-evals\.md|docs/improvement-loop\.md|claude/\.claude/README\.md)' --glob '!docs/plans/**' --glob '!agent-toolkit/**' .`
- [ ] The README contains the new link: present — `rg -n 'agent-toolkit/docs/agent-evals\.md' README.md`

#### Manual Verification:

- [ ] N/A (docs only; the rg items check the links).

---

### Phase 5: Close pass

/close-branch:
1. Scripts run first.
2. Two report-only reviewers check the whole branch diff in parallel: structure and test intent.
3. One `coder` fixes their blocking findings.
4. The review loop runs over the whole branch: review rounds and fix passes, the full check, review credit, and
   plan-verifier verdicts on the ticket's and the plan's criteria.
5. The recap sheet.

The root-cause rule applies.

#### Success Criteria

#### Automated Verification:

- [ ] The full suite is green — `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 bash tests/run.sh`
- [ ] **Agent-run**: every reviewer finding is fixed, shown wrong, or put to the user; the review loop ends done with credit recorded; every done-when in 03-decisions Direction & Constraints maps to a check above; the recap is delivered.

#### Manual Verification:

- [ ] N/A (/close-branch runs the close pass).

## Acceptance Criteria Map

The criteria are in `acceptance-criteria.md`, beside the plan. Each line names the behavior and the check that covers
it.

- Phase 1, migration test and synthetic-HOME demo:
  - AC1: one `install/stow` run leaves `pi`, Claude's local state and every agy link working.
  - AC2: untracked files from the old package dirs end up in the matching place under `agent-toolkit/`.
  - AC4: an empty `{}` auth.json does not win over the real auth.json.
  - AC6: a second `install/stow` run changes nothing.
  - AC7: shown in a synthetic HOME.
- Phase 1, migration test only:
  - AC3: a file already present under `agent-toolkit/` is never overwritten; the old file stays.
  - AC5: every link into the removed dirs is relinked, and a link into `dotfiles/scripts/` is touched only when its
    target no longer exists.
- Phase 1, checked by code read in the Close pass:
  - AC16: a checkout whose old package dirs are still tracked by git has nothing moved from them (Step A skip, which
    also skips Step B).
  - AC15: if moving state fails, `install/stow` reports the failure and does not relink `~/.claude`. A failing `mv` is
    not a likely failure, so it gets no test.
  - AC19: where the `agent-toolkit` submodule is absent, `install/stow` prints a note and carries on (the `else`
    branch).
- Phase 2:
  - AC8: a job moves the pin to the newest `toolkit-*` tag through a PR with auto-merge (pin-bump demo).
  - AC10: the pin-bump job opens a PR when pointed at a newer test tag (pin-bump demo).
  - AC17: a pin and a tag that have diverged make the scheduled job fail visibly (script exit rule).
  - AC18: a bot PR a person closed without merging is not reopened (script exit rule).
  - AC9: the pin-bump job's dry run on the current state reports no change (dry-run Agent-run check).
  - AC11: the #508 release-label writer reads the right repo (`append-jsonl-row --toolkit-version` Agent-run check).
- Phase 3:
  - AC12: `herdr-worktree` run from a submodule checkout creates the worktree beside the superproject (new test).
  - AC13: `herdr-worktree` behaves as before from a normal checkout, a bare-layout checkout and a linked worktree
    (unchanged herdr tests).
- Phase 4:
  - AC14: the README's links point at their new place under `agent-toolkit/`, and the old dotfiles copies are gone
    (rg and test items).
- Manual only:
  - AC20: after landing, running `git pull && git submodule update --init && install/stow` on the work machine
    (Phase 1 Human-only).
  - AC21: when agent-toolkit cuts a newer `toolkit-*` tag, the scheduled job opens the bot PR (Phase 2 Human-only).

## Edge Cases

Phase 1:
- A pre-pull checkout (old dirs still tracked) is skipped.
- With the submodule absent, the script prints an info line and exits 0.
- Trivial-target cases:
  - a `{}` or 0-byte target loses to a real source;
  - when both are trivial, the target is kept;
  - when both are real, the target is kept and printed.
- A symlink inside an old dir moves as a link.
- Absolute paths inside moved files are not rewritten.
- A file created through the old link between the move and the relink is moved by the next run, or reported.
- Links into `dotfiles/scripts` that resolve are kept.
- Chains through an old link, such as `~/.local/bin/pi`, are kept.
- A real file where a toolkit link belongs is left for stow to report.
- A migration failure skips fold and toolkit stow and fails the run.

Phase 2:
- No new tag: one `ls-remote`, then `is at`.
- A pin ahead of the tag gives `is ahead of`.
- A diverged or unknown pin exits 1.
- A bad `--tag` exits 2.
- A rerun with an open PR does not push again.
- A newer tag closes older bot PRs.
- A remote branch left without a PR is reused.
- A closed same-tag PR is skipped.
- With the repo setting off, `gh pr create` fails and the run goes red.
- The schedule and a manual dispatch are serialized by `concurrency`.

Phase 3:
- Normal, bare-layout and separate-git-dir checkouts behave as before.
- A linked worktree of a submodule resolves through the same git dir.
- A `core.worktree` that points to a missing dir hits the existing refusal.

## Out of Scope

- Restoring `pi/.pi/agent/{keybindings.json,models.json,trust.json}`, which were tracked in old dotfiles and are not
  in agent-toolkit. This is an open ask, Q1.
- The dangling `opencode/.config/opencode/AGENTS.md` and `.pi/APPEND_SYSTEM.md` links. They are queued separately.
- Any agent-toolkit change, the weekly tag cadence included.
- Listing `install/toolkit-migrate` in CLAUDE.md, which this lane may not edit. It is an open ask.
- Turning on the repo setting, which is the user's action.

## Testing Strategy

- One test for each likely work-losing or blocked-flow failure: the state migration (Phase 1) and herdr-worktree from
  a submodule (Phase 3).
- Agent-run demos show the brief's done-whens end to end in scratch dirs: the full `install/stow` in a synthetic HOME,
  and the pin bump against a local bare remote with a stub `gh`.
- Existing tests for touched scripts run unchanged.

## References

- ./00-ticket.md, ./02-research.md, ./03-decisions.md
- `install/stow`, `scripts/.local/lib/main-checkout.bash`, `scripts/.local/bin/herdr-worktree`,
  `agent-toolkit/.github/workflows/toolkit-release.yml`

## Plan Deviations

- 2026-12-13, Phase 1 (found by the synthetic-HOME demo; ruled by the lane session as inside AC6):
  - Assumed: a second `install/stow` run changes nothing once the migration is done.
  - Found: the second run fails on the host `scripts` package with `stow: ERROR: cannot read directory:
    dotfiles/agent-toolkit/.local/lib`. The cause is stow's fold check during `-R`. `agent-toolkit` sits inside the
    host stow dir, so host stow treats `~/.local/lib/agent-script-cap.zsh -> ../../dotfiles/agent-toolkit/scripts/...`
    as its own package `agent-toolkit` and tries to fold the dir. This is a #139 bug: every rerun of `install/stow`
    fails on every migrated machine. Reproduced in a scratch dir; `stow --no-folding -R scripts` passes.
  - Decision: the host loop stows the `scripts` package with `--no-folding` (it shares `~/.local/{bin,lib}` with the
    toolkit `scripts` package). Other host packages keep folding. The migration test does not cover this; the demo's
    second run does.
- 2026-12-13, Phase 1 follow-up (lane session): `.githooks/post-merge:55` restows the same host `scripts` package with
  `stow -R -t "$HOME" scripts`, so after a pull that adds a script it fails with the same fold error. It also gets
  `--no-folding`. Its existing test, `tests/scripts/test_post_merge_hook.py`, runs unchanged. If that test pins the
  exact stow argv, update the expectation.

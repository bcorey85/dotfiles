# Design Decisions — toolkit-rollout-1213

> Research: ./02-research.md
> Status: 14/14 resolved

## Queue

- [x] D1. Where the stale-link scan looks — from architect
- [x] D2. How stale links come back — from architect
- [x] D3. How state moves — from architect
- [x] D4. Conflict rule — from architect
- [x] D5. `__pycache__` in the old dirs — from architect
- [x] D6. Step order — from architect
- [x] D7. Where the migration code lives — from architect
- [x] D8. Where the pin-bump logic lives — from architect
- [x] D9. Token for the bot PR — from architect; repo setting flip is an open ask to the user
- [x] D10. Cadence — from architect
- [x] D11. Rerun with an existing bot PR — from architect
- [x] D12. Brief additions (herdr-worktree submodule, docs move) — from orchestrating session
- [x] D13. Where a submodule's worktree goes — from lane
- [x] D14. Doc links after the docs move — from lane
- [x] Q1. Old tracked pi files (`keybindings.json`, `models.json`, `trust.json`) that agent-toolkit does not track — from architect

## Resolved

All rulings below were made by the lane session (2026-12-13) within the brief's authority, on the architect's
recommendations, unless marked otherwise.

### 1. Stale-link scan scope

- **Choice:** Build candidate paths from the toolkit package trees: every file and dir under
  `agent-toolkit/{claude,gemini,pi,scripts}` mapped into `$HOME`, plus the direct entries of each mapped dir that is a
  real dir. This replaces the hard-coded list in `install/stow`.
- **Reasoning:** It catches `~/.gemini/statusline.sh` and `~/.gemini/config/hooks/*`, and it follows the toolkit as
  it grows.
- **Alternatives rejected:** a `find` over all of `$HOME` is slow and would rewrite tracked symlinks inside other
  dotfiles checkouts. Growing the list would miss the next nested link.
- **Trade-off accepted:** a stale link at a path the toolkit no longer has, inside a dir the toolkit no longer has,
  is not found.

### 2. Stale-link match and recreation

- **Choice:** Match the one-hop target only: make it absolute from the link's dir and normalize it lexically in bash.
  The link is stale when the target lies under `$DOTFILES_DIR/{claude,gemini,pi}/`, or under
  `$DOTFILES_DIR/scripts/` and does not exist. Remove stale links and let the toolkit `stow -R` recreate them.
- **Reasoning:** `readlink -f` follows chains. It would delete `~/.local/bin/pi` (→ `~/.pi/agent/bin/pi`), and
  nothing recreates that link. A link made with `ln -sfn` is not owned by stow, so the next `stow -R` conflicts on it.
- **Alternatives rejected:** a `readlink -f` match makes pi command-not-found. Retargeting gives a stow conflict on
  every later run.
- **Trade-off accepted:** a hand-made link into an old dir that the toolkit does not ship is removed and reported.

### 3. State move

- **Choice:** Merge recursively from `dotfiles/{claude,gemini,pi}` into `agent-toolkit/{claude,gemini,pi}`, keeping
  the same relative path. When the target is absent, `mv` the whole entry. When both are dirs, recurse. When both are
  files, apply D4. Afterwards, `rmdir` empty source dirs bottom-up. Never `rm -rf`. Skip a package whose old dir has
  tracked files in dotfiles. Use an explicit `[ -e ]`/`[ -L ]` test, never `mv -n`.
- **Reasoning:** One rename keeps `npm/` and `projects/` cheap.
- **Alternatives rejected:** `rsync` is not on every platform. `stow --adopt` copies in the wrong direction.
- **Trade-off accepted:** none worth noting.

### 4. Conflict rule

- **Choice:** No-clobber, except that a target which is 0 bytes or only `{}` plus whitespace loses to a source that
  is not. This holds for any file name. A source that conflicts stays in the old dir, gets one `print_info` line, and
  does not fail the run.
- **Reasoning:** This is the brief's empty-`{}` auth.json case. Failing the run would make every rerun fail.
- **Alternatives rejected:** strict no-clobber leaves the real auth.json in the old dir. Merging JSONL risks
  duplicate rows on a rerun.
- **Trade-off accepted:** the user merges two real copies of a log by hand.

### 5. `__pycache__` in old dirs

- **Choice:** Delete `__pycache__` dirs in the old source tree before the move.
- **Reasoning:** They are regenerable caches of deleted tracked code. Without this the old dir never empties, and
  every run prints hundreds of conflicts. No user data is lost.
- **Alternatives rejected:** moving them prints conflicts forever. Skipping them leaves the old dir in place forever.
- **Trade-off accepted:** none.

### 6. Step order

- **Choice:** state move → stale-link sweep → `agy-settings-fold` → toolkit stow.
- **Reasoning:** The empty `{}` case arises only when a relink happens before the move.
- **Alternatives rejected:** keeping the fold first relinks gemini before the sweep.
- **Trade-off accepted:** none.

### 7. Migration code location

- **Choice:** A new `install/toolkit-migrate` that runs the move and the sweep. It takes `HOME` from the environment
  and finds `DOTFILES_DIR` from its own path. `install/stow` calls it in the toolkit block.
- **Reasoning:** A synthetic-HOME run and a test can drive it without stowing every host package.
- **Alternatives rejected:** inline in `install/stow`, which can only be exercised by running the whole install.
- **Trade-off accepted:** one more install script.

### 8. Pin-bump logic location

- **Choice:** `.github/scripts/toolkit-pin-bump` (bash), with `--dry-run`, `--tag <name>` and `--remote <url>`. It reads
  the newest `toolkit-[0-9]{4}-W[0-9]{2}` tag with `git ls-remote`, peels it, and bumps only when the pin differs and
  is an ancestor of the tag commit (checked with a blobless fetch into a temp repo). It sets the gitlink with
  `git update-index --cacheinfo`.
- **Reasoning:** The done-when needs a local dry run and a test-tag run.
- **Alternatives rejected:** inline workflow bash cannot be dry-run. A tool in agent-toolkit is ruled out.
- **Trade-off accepted:** none.

### 9. Token for the bot PR

- **Choice:** `GITHUB_TOKEN` with `contents: write`, `pull-requests: write` and `actions: write`. The job pushes the
  bot branch, opens the PR, turns on auto-merge, then dispatches `script-tests.yml` on the bot branch. That puts the
  required check on the bot head.
- **Reasoning:** No long-lived secret. A dispatch is the one GITHUB_TOKEN event that starts a workflow, and its check
  run lands on the head sha. The code is the same whatever the token, so only a repo setting depends on the ruling.
- **Alternatives rejected:** a PAT puts a broad long-lived credential in a public repo. A GitHub App means more setup
  for the user; it stays the fallback.
- **Trade-off accepted:** the user must turn on the dotfiles setting "Allow GitHub Actions to create and approve pull
  requests" before the job can open a PR. That is a security-setting change, so it is an open ask to the user. It
  went to the orchestrating session on 2026-12-13, which was not reachable, so the final report carries it. Whether
  the ruleset's `require_extra_approval_for_unattributed_changes` blocks auto-merge is unknown until a real bot PR
  exists.

### 10. Cadence

- **Choice:** A daily cron plus `workflow_dispatch` with `tag` and `dry_run` inputs.
- **Reasoning:** The tag is cut on the first landing of the week. A daily run lags by at most a day, and a no-change
  run is one `ls-remote`.
- **Alternatives rejected:** a weekly cron lags up to a week. `repository_dispatch` needs a token in agent-toolkit.
- **Trade-off accepted:** a daily Actions run.

### 11. Rerun with an existing bot PR

- **Choice:** One branch per tag, `bot/toolkit-pin-<tag>`. An open PR for the same tag is a no-op, apart from
  re-requesting auto-merge and dispatching script-tests when its head has no run. An open bot PR for an older tag is
  closed with a comment.
- **Reasoning:** A force-pushed fixed branch hides history, and a failed bot PR would otherwise linger.
- **Alternatives rejected:** a fixed branch.
- **Trade-off accepted:** a failed bot PR waits for the next tag or a person.

### Q1. Old tracked pi files

- **Choice:** Not restored by this lane. It goes to the final report as an open ask.
- **Reasoning:** The brief's done-when covers untracked state. These files were tracked and dropped in #510, and the
  hand-migrated home machine runs pi without them. Restoring them is a content decision for the user.
- **Alternatives rejected:** restoring them from `551dd35f7^` would make the submodule dirty with files nobody chose
  to keep.
- **Trade-off accepted:** if they matter, the work machine loses them on pull.

### 12. Brief additions from the orchestrating session (ruled 2026-12-13)

- The orchestrating session added two items to the lane on 2026-12-13. Both are part of the rollout:
  1. `herdr-worktree` must accept a submodule checkout (such as `~/dotfiles/agent-toolkit`) as its main checkout,
     with no change to normal, bare-layout or linked-worktree behavior. Today it refuses with "the main checkout ...
     is bare, missing or not a work tree". The root cause is shared with agent-evals #598.
  2. agent-toolkit PR #2 moves `docs/agent-evals.md` and `docs/improvement-loop.md` into `agent-toolkit/docs`. Delete
     the dotfiles copies and point dotfiles links at `agent-toolkit/docs/...`.
- Also from the orchestrator: `merge_gate.py` refuses every landing until #598 lands. Push and report as usual; the
  orchestrator lands.

### 13. Where a submodule's worktree goes

- **Choice:** In `scripts/.local/lib/main-checkout.bash`, `worktree list --porcelain` names a submodule's first entry
  as its git dir (`.git/modules/<name>`). When that dir is a git dir with `core.worktree` set, resolve
  `core.worktree` against it and use the resolved dir as the main checkout. `herdr-worktree` puts the new worktree
  beside the superproject: `<superproject parent>/<submodule name>-<suffix>`, e.g. `~/agent-toolkit-<suffix>`.
- **Reasoning:** The default sibling rule would put the worktree inside the dotfiles checkout, where it shows up as
  an untracked dir in dotfiles.
- **Alternatives rejected:** `dirname` of the submodule, which nests the worktree in dotfiles.
- **Trade-off accepted:** submodule worktrees sit at the home level, named after the submodule.

### 14. Doc links after the docs move

- **Choice:** Delete `docs/agent-evals.md` and `docs/improvement-loop.md`. The `README.md` link points to
  `agent-toolkit/docs/agent-evals.md` and `agent-toolkit/docs/improvement-loop.md`.
- **Trade-off accepted:** until the pin includes agent-toolkit PR #2 (still open on 2026-12-13), those links dangle.
  The pin bump from #593 closes that gap.

### Not in scope (found during exploration)

- The dangling `opencode/.config/opencode/AGENTS.md` and `.pi/APPEND_SYSTEM.md` links are queued separately, not fixed
  here.
- Running `install/stow` from a linked worktree is out of scope. The migration's prefix checks use that tree's
  `$DOTFILES_DIR`, so it finds nothing to move there.

## Direction & Constraints

- Lane brief from the orchestrating session (2026-12-13) sets the done-when for each item, tighter than the issue text:
  - #595: `install/stow`, run on a machine still in the pre-#139 layout after `git pull && git submodule update --init`,
    leaves `pi`, Claude's local state and every agy link working with no hand step. It moves untracked files from the
    old `dotfiles/{claude,gemini,pi}` package dirs into the matching place under `agent-toolkit/` without overwriting a
    file already there; an empty `{}` auth.json written after the relink must not win over the real one. It relinks
    any link under `$HOME` that points into the removed dirs. A second run changes nothing. Shown with a run in a
    synthetic HOME, never this machine's real HOME.
  - #593: a job moves dotfiles' `agent-toolkit` pin to the newest `toolkit-*` tag through a PR with auto-merge, gated
    by the ruleset's required `script-tests` check. Its dry run on the current state reports no change (pin already at
    `toolkit-2026-W50`), and it opens a PR when pointed at a newer test tag. Check #508's release-label writer.
- `dotfiles/scripts` is still a live host package: only `claude`, `gemini`, `pi` are removed dirs whose untracked files
  move. A link into `dotfiles/scripts/` is stale only when its target no longer exists.
- #508 writer check (done in research, section 8, and by running it): `append-jsonl-row --toolkit-version` resolves the
  stowed script physically into the `agent-toolkit` submodule checkout and reads its tags; it prints
  `toolkit-2026-W50`, exact=true, for pin 9f081042. No fix needed. dotfiles' own leftover tag `toolkit-2026-W50`
  (792bb0c5) is not read by it.
- Tests: add one only for a likely work-losing bug no existing test catches; test the command a caller runs.
- Protected paths (`install/stow`, `.github/workflows/`, `tests/*`): the orchestrating session lands with `land_lane.py`.
- No edits to `settings.json` or any CLAUDE.md. Never touch the real `~/.claude`, `~/.pi`, `~/.gemini`.
- Weekly tag cadence in agent-toolkit (issue #593 step 1): a tag already exists; `toolkit-release.yml` cuts one on the
  first green master dispatch of each ISO week, which `land_lane.py` triggers on every landing. The brief's done-when
  does not ask for more, so this lane leaves agent-toolkit unchanged.

### Design gaps from the architect's plan (ruled by the lane session, 2026-12-13, as the architect called them)

- GAP1: the sweep builds candidates from `git ls-files` of the toolkit packages plus direct entries of each mapped real
  dir; it does not walk untracked runtime trees.
- GAP2: a `toolkit-migrate` failure adds it to `FAILED` and skips agy-settings-fold and toolkit stow, so `~/.claude`
  is never relinked away from state that did not move.
- GAP3: README's `ticket lifecycle` link also moves to `agent-toolkit/claude/.claude/README.md`; it dangles today.
- GAP4: the candidate walk stops at the first symlink on each mapped path.
- GAP5: a pin and tag that diverged exits 1, so the scheduled run goes red and GitHub emails the owner.
- GAP6: a closed, unmerged bot PR for the current tag means that tag is skipped; a person's close is respected.

### Acceptance criteria (ruled by the lane session, 2026-12-13)

- The issues hold no criteria, so the owner is `plan`. `spec-criteria` drafted AC1-AC21 from the issues, the brief's done-whens and the ruled gaps. The lane session adopted them as drafted; they restate the brief and cut nothing.
- Damage question 1 (the bot PR never gets a check): settled by D9 and D11. A failed `gh` call turns the run red; a failed check leaves the PR open until the next tag supersedes it. No retry.
- Damage question 2 (a kept conflict may hold a credential): the migration ends with a warning line that names the count of kept conflicts and the old dir to check by hand. The exit code stays 0, so reruns stay green.

### Plan review round 1 repairs (lane session, 2026-12-13)

Shard A had 1 blocker and 4 gaps; shard B had 1 blocker and 3 gaps. All are repaired in spec.md:
- The demo creates real `~/.local/{bin,lib}` before the old stow, and runs from the committed HEAD after the Phase 1
  commit.
- `install/stow` gets an `else` note when the submodule is absent.
- A package skipped as pre-pull is skipped in the sweep too.
- The migration test adds a resolving `dotfiles/scripts` link, and the plan carries an AC map. AC15, AC16 and AC19
  are checked by code read in the Close pass.
- The pin bump builds its commit with a temp index and `commit-tree`, never moving the caller's HEAD. It acts on the
  cwd repo, and reads the `TAG`/`DRY_RUN` env, where only exactly `true` means dry.
- Phase 3 names prune as the second reader of the first porcelain entry. It is left unchanged, and its tests run.
  `main_checkout_of` has no caller and is deleted.

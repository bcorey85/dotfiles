# Four herdr lane script fixes

> Ticket: ./00-ticket.md (four queue items)
> Research: ./02-research.md (goal-blind, produced before design began)
> Decisions: ./03-decisions.md (the design-resolution ledger)
> Reproduction: ./reproduction.md
> Date: 2026-11-29

<!-- Source precedence: on anything concrete, THIS file wins over the ledger (which records why, not what). A disagreement between them is a spec bug — report it. -->

## Summary

Four herdr lane defects are fixed. The four herdr test files pass with no network. `herdr-worktree` never starts a lane on a stale base without a word. A lane close judges the one named worktree before any workspace closes, waits a bounded time for agents and processes to leave, judges again, removes that worktree when it is clean and pushed, and only then drops the lane entry. Every keep exits nonzero with its reason.

## Phase Status

- [x] Phase 1: The four test files pass with no network — contracts folded in, independent slice (risk: low)
- [x] Phase 2: Base gaps in herdr-worktree (risk: low)
- [x] Phase 3: Prune `--remove`, the pushed module, `--check` by the close rules (risk: high)
- [x] Phase 4: The close path and the sweep's reading (risk: high)
- [x] Phase 5: Close pass — /close-branch parallel review, one fix, fix-diff gate, recap (risk: high)

## Decisions

1. Lane base behind its upstream — behind only: base on the fetched upstream tip, one line; ahead and behind: refuse before any change; else as today.
2. `--base` — fetch origin's default branch, count, one stderr line above zero, create anyway, silent at zero.
3. Item 2's warning without `--base` — none.
4. Pushed — the tip is on, or an ancestor of, a head that origin lists now and whose object is local. Any failed step keeps the tree.
5. Merged only into an unpushed local integration branch — kept.
6. Untracked `docs/plans/<lane>/` — dirt for an unmerged branch; deleted with the tree for a merged one, as today.
7. Local branch of an unmerged pushed lane — kept and said; a merged one is deleted as today.
8. A keep verdict — refuse before any workspace closes; exit 1 with the reason.
9. Order — verdict, close workspaces, wait, full re-check, remove the tree, drop the entry.
10. Mechanism — `herdr-worktree-prune --remove`; `--check` uses the same close rules; `--apply` and `--branches` stay merged-only.
11. Other lanes — only with `--close --prune`.
12. Caller inside the tree — refused up front.
13. Occupied after the close — tree and entry kept, nonzero, rerun named.
14. MISE_OFFLINE — set at import in `toolkit_paths.py`, and both `2>&1` sites fixed.
15. Stderr capture — one sourced helper.
16. Keeps beyond clean and pushed — all stand; the process keep waits a bounded time first; every keep exits nonzero.
17. Main checkout gone with the folder present — refused, entry kept.
18. Workspace with the folder name and no checkout path — refused up front under plain herdr; closed under tuios.
19. Gone folder with a working agent — the agent refusal comes first, as today.
20. Caller in a removed directory — not inside the tree; the close goes on.
21. Kept line — one whole-line template per verb.

## Approaches Considered and Not Taken

Three.

- `git fetch --prune` plus remote-tracking refs as proof of a push: changes refs other work reads, and a stale ref claims a push that is gone.
- `git worktree remove --force` and `branch -D`: removes work that the checks missed.
- The whole-checkout prune with an exclude list: touches other lanes by default.

## Constraints

- A close never removes a dirty tree, a branch with commits that are not pushed, or any worktree but the named one. Any unknown keeps the tree.
- Product code never runs `--force`, `branch -D`, `fetch --prune`, and never kills a process.
- No test uses the real herdr server, lane file or origin. Run no live `herdr-worktree`, `herdr-lane-resume` or prune. Tests use scratch repos, bare origins and stubs.
- No full suite on this machine. Every test command below runs with this prefix: `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0`. The gate is the GitHub script-tests run on the pushed hash.
- No edit to any CLAUDE.md, `settings.json` or `claude/.claude/orchestration.md`. Two files describe the old close, `claude/.claude/orchestration.md:37` and `CLAUDE.md:48`; the final report proposes their new lines.
- bash 3.2 and macOS: no `timeout`, no associative arrays, no `mapfile`. `herdr-worktree`'s fetches have no timeout, as its network calls today. Python 3.10. No new dependency.
- `herdr-worktree-prune` is 872 lines and must stay under 1000 (`exercised`).
- A path or environment default shared by two scripts under `scripts/.local/bin` lives in a sourced file under `scripts/.local/lib`.
- `git rev-list --ignore-missing` with an absent hash ignores it and keeps the count right (`exercised` on git 2.56). The architect ran no other git fact in this plan: each needs the test its phase names.
- `tests/lint.sh` reads only `.py` files; the prune script has no suffix (`exercised`).
- Out of scope: ignored files go with the tree and skip-worktree edits do not show in status, both as today.

## External Contracts

- `git ls-remote --heads origin` (`declared-only`, upgraded by `test_worktree_pushed.py` against a real bare origin): lists `<hash>\t<ref>` for heads that exist now. If misread, a close removes the only copy of a commit.
- `git for-each-ref` upstream fields, `[gone]` track text (`declared-only`, upgraded by the Phase 2 tests): misread, a gone upstream stops a lane start.
- `git worktree remove` without `--force` (`exercised` by the existing prune tests): refuses a dirty tree.
- herdr and tuios through `herdr-api` (`exercised` by the existing stubs): an agent or workspace list that does not answer is unknown, never empty.
- mise `MISE_OFFLINE=1` (`exercised`, reproduction.md): no network call.
- `herdr-worktree-prune --check` JSON: keys `path`, `branch`, `verdict`, `code`, `reason` stay; `code` gains `not pushed`. Readers: `herdr-lane-resume` only.
- `herdr-lane-sweep` runs `herdr-lane-resume --close <name>` and reads its exit code and stderr; `herdr-worktree` prints the sweep's lines. If a kept lane exits 0, the sweep reports it closed.

## Approach

- Values and policy stay apart: the new libs return facts (`base-gap.bash`, `worktree_pushed.py`, `worktree_processes.py`), the scripts decide.
- One chain of checks judges a tree. A close, `--check` and `--remove` read the same list; `--apply` keeps its own.
- The CLI contracts are in the phases that build them.
- Readability: early returns, an inner result named before it is passed, a lookup beside its guard.

## Dependencies

None to install.

### Reuse Map

| Unit | Use |
|---|---|
| `scripts/.local/lib/worktree_git.py` `git`, `Result`, `Repo`, `merged_into`, `branch_tip`, `list_worktrees`, `real`, `inside`, `show`, `Tally`, `PruneError`, `HEADS_PREFIX`, `run` | every git call and path test in prune and the new modules; `git(..., timeout=)` returns 127 on a timeout |
| `scripts/.local/lib/worktree_branches.py` `delete_branch`, `BranchDeletion` | branch delete after `--remove` |
| `scripts/.local/lib/quiet_git.py`, `lane_list.py` | under `git()`; the lane read |
| `evaluate`, `recheck`, `remove_one`, `CHECKS`, `take_world`, `take_tree_world`, `delete_branch_after_removal` in `herdr-worktree-prune` | `--remove` goes through them; no second removal path |
| `find_entry`, `lane_entry`, `workspaces_on`, `agents_in`, `working_agent_pane`, `close_workspaces`, `wait_for_agents_to_leave`, `checked_close_wait`, `real_path` in `herdr-lane-resume`, `main_checkout_of` in `scripts/.local/lib/main-checkout.bash` | the close path |
| `lane_entry_exists` in `herdr-lane-sweep` | kept |
| `tests/scripts/stubs.py`, `toolkit_paths.py`, prune `Lab`, `add_origin_with_default_master` | tests |

New units, with nothing above that covers them: `capture-apart.bash` (no bash helper separates the streams), `base-gap.bash` (no bash helper counts commits or reads an upstream), `worktree_pushed.py` (`merged_into` reads local refs; D4 needs the live remote), `worktree_processes.py` (moved out of prune for size, plus a wait), `toolkit_paths.set_mise_offline`.

## Implementation Plan

Contracts are folded into each phase. The phases share only the prune verb, which Phase 3 ships whole with its own tests before Phase 4 calls it, so there is no separate Phase 0.

### Acceptance Criteria

- **Criteria file**: `acceptance-criteria.md` beside the plan

## Phase 1: The four test files pass with no network

### Overview

`test_herdr_lane_resume.py`, `test_herdr_worktree_watch.py`, `test_herdr_wake_limited.py` and `test_herdr_lane_sweep.py` pass with the network blocked and no MISE_OFFLINE set by the caller. A warning on a helper's stderr no longer breaks a close or the watch.

### Changes Required:

#### 1. Test harness

**Files**: `tests/scripts/toolkit_paths.py`, `tests/scripts/test_toolkit_paths.py`
**Changes**: `set_mise_offline()` does `os.environ.setdefault("MISE_OFFLINE", "1")` and is called at import. Tests, each in a child interpreter: `test_import_sets_mise_offline_when_the_caller_did_not`, `test_import_keeps_a_mise_offline_the_caller_set`.

#### 2. Capture helper

**Files**: `scripts/.local/lib/capture-apart.bash` (new), `scripts/.local/bin/herdr-lane-resume`, `scripts/.local/bin/herdr-worktree-watch`, `tests/scripts/stubs.py`
**Changes**: `capture_apart "$@"` puts stdout in `captured_out`, stderr in `captured_err` through a `mktemp` file that it removes, and returns the command's status. A failed `mktemp` returns 1 and says so in `captured_err`. Safe under errexit (`|| status=$?`). `agents_in` (herdr-lane-resume :103-110) and `lane_entry_for_worktree` (herdr-worktree-watch :79) use it. Failure text: `captured_err`, or `captured_out` when that is empty, then today's suffix. A success prints no stderr. `SOURCED_LIBS` in `stubs.py` gains the file.

#### 3. Tests

**Files**: `tests/scripts/test_herdr_lane_resume.py`, `tests/scripts/test_herdr_worktree_watch.py`
**Changes**: `test_stderr_noise_from_a_successful_agent_list_does_not_break_a_close` (a `python3` shim first on PATH warns on stderr for `session_pane.py agents-in`, then execs the real python3), `test_a_failed_agent_list_still_prints_its_stderr_reason` (guard; its failure is driven from the same shim), `test_stderr_noise_from_the_lane_lookup_still_finds_the_entry` (a `python3` shim first on PATH writes a WARN, then execs the real one). The watch pin at :182 (`bad lane file`) stays.

#### 4. Change note

**Files**: `docs/changes/` (one new note and the generated pages)
**Changes**: the main session writes it; kind `fix`, test `test_import_sets_mise_offline_when_the_caller_did_not`.

### Success Criteria

#### Automated Verification:

- [ ] **Test-verified**: the harness tests pass, the two new ones included (GREEN before the change) — `python3 tests/parallel_tests.py test_toolkit_paths.py`
- [ ] **Test-verified**: the new tests exist (presence; RED before the change) — `rg -n "def test_import_sets_mise_offline_when_the_caller_did_not" tests/scripts/test_toolkit_paths.py`
- [ ] **Test-verified**: the stderr test exists (presence; RED before the change) — `rg -n "def test_stderr_noise_from_a_successful_agent_list_does_not_break_a_close" tests/scripts/test_herdr_lane_resume.py`
- [ ] **Test-verified**: the touched herdr files and their neighbors pass (GREEN before the change) — `python3 tests/parallel_tests.py test_herdr_lane_resume.py test_herdr_worktree_watch.py test_herdr_wake_limited.py test_herdr_lane_sweep.py test_herdr_worktree.py test_herdr_phase_change.py`
- [ ] **Lint-verified**: lint passes — `bash tests/lint.sh tests/scripts/toolkit_paths.py tests/scripts/test_toolkit_paths.py tests/scripts/stubs.py tests/scripts/test_herdr_lane_resume.py tests/scripts/test_herdr_worktree_watch.py`
- [ ] **Agent-run**: the four files pass under the blocked-network recipe of `reproduction.md` with MISE_OFFLINE unset (before: 56 failures in 206 tests).

#### Manual Verification:

- [ ] N/A: the tests run the real scripts by subprocess.

---

## Phase 2: Base gaps in herdr-worktree

### Overview

A lane started from a branch behind its upstream starts from the upstream tip, or is refused when the branch also holds unpushed commits. `--base` that lacks default-branch commits says so and goes on.

### Changes Required:

#### 1. Base facts

**File**: `scripts/.local/lib/base-gap.bash` (new)
**Changes**: values only, no policy.
- `missing_commit_count <dir> <base> <ref>`: `git rev-list --count base..ref`; returns 1 and prints nothing when either side does not resolve to a commit.
- `upstream_of <dir> <branch>`: `git for-each-ref --format='%(upstream)|%(upstream:remotename)|%(upstream:remoteref)|%(upstream:track)'`.
- `fetch_quietly <dir> <remote> <ref>`: `GIT_TERMINAL_PROMPT=0 git fetch --quiet`, never `--prune`.

#### 2. The script

**Files**: `scripts/.local/bin/herdr-worktree`, `tests/scripts/stubs.py`
**Changes**: all of it before the sweep, the claim and the stale-entry removal.
- With `--base`: resolve `"$base^{commit}"` or fail `cannot resolve base <base>`. Then fetch origin's default branch and count `<base>..origin/<default>`. Above zero: one stderr line with the count and the base, and the worktree is still created. Zero: nothing. A failed fetch warns and compares with the last known ref. When the ref is absent, whatever the fetch returned, one `not checked` note names the ref (and the failed fetch) and the run goes on with the base as it is; an absent upstream ref gets the same note. `worktree add` gets the value the caller typed. Origin with no origin/HEAD: one `not checked` note. No origin: silent. The base is never moved.
- Without `--base`: today's default-branch rule first. If the base is still HEAD, read the branch with `symbolic-ref --quiet --short HEAD` in `$checkout`:
  - detached, no upstream, remote `.`, or an empty `%(upstream)`: silent, as today;
  - `[gone]`, read before any fetch: one note, no fetch, base HEAD;
  - otherwise fetch the upstream (a failed fetch warns and compares with the last known ref) and count both ways:
    - behind only: one line with the upstream and the count; the base is the upstream tip's hash, so the new branch gains no tracking;
    - ahead and behind: exit 1; the message names both counts, the upstream, `--base <upstream>` and `--base HEAD`;
    - ahead only or equal: silent, as today.
- The header docs (:16-19, :65-66) say the new rule. `SOURCED_LIBS` gains the lib.

#### 3. Tests

**File**: `tests/scripts/test_herdr_worktree.py`
**Changes**: G marks a guard that passes before too; every other test fails before. Assert absence of a text with `assertNotIn`: push output shares stderr. Pins :632 and :650 stay.
- `test_a_lane_from_a_branch_behind_its_upstream_starts_from_the_upstream_tip` (subTests fork and fresh)
- `test_a_branch_ahead_and_behind_refuses_before_any_change` (no sweep, claim, herdr call or entry removal; both counts and both `--base` hints)
- `test_a_branch_only_ahead_or_equal_stays_silent` (G)
- `test_a_gone_upstream_prints_one_note`
- `test_no_upstream_detached_or_local_upstream_stays_silent` (G)
- `test_a_failed_upstream_fetch_warns_and_compares_with_the_last_known_ref`
- `test_a_linked_worktree_caller_uses_its_own_upstream`
- `test_without_origin_head_a_non_lane_run_behind_its_upstream_starts_from_the_tip`
- `test_base_lacking_default_branch_commits_prints_count_and_base_and_creates`
- `test_base_holding_every_default_branch_commit_prints_nothing` (G)
- `test_a_failed_default_branch_fetch_warns_and_still_counts`
- `test_a_failed_fetch_with_no_last_known_ref_prints_one_not_checked_note_and_creates`
- `test_explicit_base_head_on_an_ahead_and_behind_branch_is_neither_moved_nor_refused` (G)
- `test_base_without_origin_head_prints_one_not_checked_note`
- `test_base_without_origin_prints_nothing` (G)
- `test_an_unresolvable_base_fails_before_the_sweep`

#### 4. Change notes

**Files**: `docs/changes/` (two new notes and the generated pages)
**Changes**: the main session writes them; kind `fix`; tests `test_a_lane_from_a_branch_behind_its_upstream_starts_from_the_upstream_tip` and `test_base_lacking_default_branch_commits_prints_count_and_base_and_creates`.

### Success Criteria

#### Automated Verification:

- [ ] **Test-verified**: the new tests and every existing test of the script and its neighbors pass (GREEN before the change) — `python3 tests/parallel_tests.py test_herdr_worktree.py test_herdr_phase_change.py test_herdr_lane_resume.py test_herdr_lane_sweep.py`
- [ ] **Test-verified**: the lane-base test exists (presence; RED before the change) — `rg -n "def test_a_lane_from_a_branch_behind_its_upstream_starts_from_the_upstream_tip" tests/scripts/test_herdr_worktree.py`
- [ ] **Test-verified**: the `--base` test exists (presence; RED before the change) — `rg -n "def test_base_lacking_default_branch_commits_prints_count_and_base_and_creates" tests/scripts/test_herdr_worktree.py`
- [ ] **Lint-verified**: lint passes — `bash tests/lint.sh tests/scripts/test_herdr_worktree.py tests/scripts/stubs.py`
- [ ] **Agent-run**: each test not marked G fails on the script of `d3355f7c6`; the list is recorded.

#### Manual Verification:

- [ ] N/A: the tests run the real script on scratch repos.

---

## Phase 3: Prune `--remove`, the pushed module, `--check` by the close rules

### Overview

`herdr-worktree-prune --remove <path>` removes one named worktree when it is clean and pushed, merged or not, and nothing else. `--check` gives the same verdict in advance. `--apply` and `--branches` behave as today.

### Changes Required:

#### 1. Process module

**File**: `scripts/.local/lib/worktree_processes.py` (new)
**Changes**: moved from prune with no behavior change: `Process`, `PROC_ROOT`, `LSOF_TIMEOUT_SECONDS`, `proc_is_usable`, `process_name`, `processes_from_proc`, `processes_from_lsof`, `read_processes`. New `wait_for_processes_to_leave(tree_path, seconds)`: polls `read_processes()` every 0.5 s until no process has its cwd inside the tree, until the read gives `None`, or until a monotonic deadline. It kills nothing and returns no verdict. Zero seconds reads nothing.

#### 2. Pushed module

**Files**: `scripts/.local/lib/worktree_pushed.py` (new), `scripts/.local/lib/worktree_git.py`
**Changes**: `worktree_git.py` takes `FETCH_TIMEOUT_SECONDS`, which prune and this module import. `pushed_verdict(repo, branch, tip)` returns the dataclass `PushedVerdict(unpushed_count, error)`:
- resolve the tip as a commit first (an unresolvable tip is an error: `--ignore-missing` would drop it and count 0);
- `git ls-remote --heads origin` with a timeout, parsed into hash and ref; a line that does not parse is an error;
- own branch listed: `git fetch --quiet --no-tags --refmap= origin refs/heads/<b>` with a timeout; a failure is an error. Not listed: no fetch. `start_up` already fetched the default branch;
- `git rev-list --count --ignore-missing <tip> --not <listed hashes>`. Zero heads: no `--not`, so every commit is unpushed.

#### 3. Branch delete

**File**: `scripts/.local/lib/worktree_branches.py`
**Changes**: `BranchDeletion` gains `unmerged: bool = False`, set only on the `verdict.target is None` return.

#### 4. Prune

**File**: `scripts/.local/bin/herdr-worktree-prune`
**Changes**:
- `--check <path> [--lane <name>]`: exit 0 with JSON, 1 on an error, 2 on usage.
- `--remove <path> [--lane <name>] [--wait <seconds>]`, `--wait` a whole number, default 0. stdout: `removed <path>  [<branch>]  <size>`, then `deleted branch <b>` or `branch <b> kept (not merged)`. Exit 0: the tree is gone (a branch that could not be deleted is only a stderr warning). Exit 1: kept, failed, or the path is no worktree of this repo; stderr has `kept <path> (<code>): <reason>` or `failed …`. Exit 2: a missing or extra path, a bad `--wait`, `--lane` or `--wait` without its verb, `--wait` with `--check`, `--remove` with `--apply` or `--branches`.
- `NOT_PUSHED = "not pushed"`. `check_pushed` gives `<n> commits not on any branch of origin`, or `cannot check` on an error. `check_herdr_read` gives `cannot check` when the workspace list or the agent folders are None; it is in the close lists only.
- `CLOSE_CHECKS = (check_main, check_current, check_bare, check_folder, check_locked, check_detached, check_default, check_lane_open, check_pushed, check_tree_state, check_stash, check_process, check_herdr_read, check_herdr)`. `check_herdr` stays whole and unchanged; its label predicate (no checkout path, the label is the folder name) becomes a named function that the new `check_herdr_label` shares, with the same text and code. `OCCUPANCY_CHECKS` and `TREE_STATE_CHECKS` are deleted.
- `check_verb_checks(under_tuios)` is `CLOSE_CHECKS` minus what a close clears itself (`check_current`, `check_process`, `check_herdr`), plus `check_herdr_label` unless `TUIOS_SOCKET` is set and not empty: a plain-herdr close never closes a label match, so `--check` refuses it. `check_herdr_read` stays in, because a list that does not answer makes `--remove` keep the tree.
- `take_tree_world(repo, state)` reads herdr through `read_herdr(state)` for those two checks and sets `closing_lane`. It still reads no processes.
- `check_lane_open`: `closing_lane: str | None` on `RunState` and `World`. None: as today. Set: an unread lane list keeps (`cannot check`); only entries whose name equals `closing_lane` AND whose `real(worktree) == real(tree.path)` are dropped; any other entry that holds the tree, of all of them, keeps it (`lane_open`, `lane <other> also names this worktree; remove its entry (lanes.py remove <other>) first`). `credited_worktrees` (merge credit) is never waived.
- Plan files: one helper `plan_files_are_leftover(repo, world, tree)` is true when `merged_into` names a target with no error. `check_tree_state` applies the plan-file exception only when it is true, and asks only when plan entries exist. `remove_one` calls `delete_plan_files` only when it is true on the fresh world. `recheck` returns `(keep, tree, world)`. The "already known merged here" comment goes.
- `RunState` gains `checks` (required), `closing_lane=None` and `wording=APPLY_WORDING`. `Wording(kept_line, to_stderr)` is a frozen dataclass for `kept` and `failed` lines only; `kept_line` is a `str.format` template over path, branch, code and reason, and the stream is looked up at print time. `APPLY_WORDING`: today's line, `kept    {path}  [{branch}]  changed since the list: {reason}`, on stdout. `REMOVE_WORDING`: `kept {path} ({code}): {reason}` on stderr, which the sweep reads as the reason. World notes print on stdout for both. `recheck` judges with `state.checks`.
- `--remove`: `find_tree(worktrees, path)` (shared with `check_path`), then the process wait, then `remove_one` once with a fresh world and the full `CLOSE_CHECKS`. Exit 0 only when `tally.removed == 1`.
- Argument parsing moves out of `main`. The help text covers the verbs and the close rules.
- `--apply` and `--branches` keep their merged-only rules and texts.

#### 5. Tests

**Files**: `tests/scripts/test_worktree_pushed.py` (new), `tests/scripts/test_herdr_worktree_prune.py`, `tests/scripts/test_herdr_lane_resume.py`
**Changes**:
- `test_worktree_pushed.py`, with a real bare origin: pushed and unmerged; unpushed counts; pushed by name with no upstream; remote branch deleted with a stale tracking ref is unpushed; remote branch deleted but merged to the default is pushed; remote ahead is pushed; force-pushed remote is unpushed; merged into a pushed integration branch is pushed; merged only into a local integration branch is unpushed; a fresh lane with no commits is pushed; `ls-remote` failure, `ls-remote` timeout, own-branch fetch failure and an unresolvable tip are errors; no tracking ref is written.
- `RemoveVerbTest` in the prune test file: `test_remove_takes_a_pushed_unmerged_tree_and_keeps_its_branch`, `test_remove_deletes_a_merged_branch`, `test_remove_leaves_every_other_merged_tree`, `test_a_dirty_tree_is_kept`, `test_an_unpushed_tree_is_kept` (asserts the whole `kept <path> (<code>): <reason>` line), `test_untracked_plan_files_keep_an_unmerged_tree_and_go_with_a_merged_one`, `test_the_named_lane_entry_is_waived_for_its_exact_worktree_only`, `test_a_second_entry_on_the_same_path_keeps_the_tree` (both entry orders), `test_an_entry_of_an_enclosing_worktree_keeps_the_tree`, `test_an_unread_lane_list_keeps_the_tree`, `test_locked_detached_default_stash_submodule_and_nested_repo_keeps_exit_1_with_the_reason` (subTests), `test_a_herdr_list_that_does_not_answer_keeps_the_tree`, `test_a_workspace_on_the_tree_keeps_it`, `test_remove_waits_for_a_process_that_exits_in_time` (holder `sleep 2`, `--wait 10`), `test_a_process_that_outlives_the_wait_keeps_the_tree_and_exits_1` (`sleep 300`, `--wait 1`), `test_without_wait_a_process_keeps_the_tree_at_once`, `test_a_tree_dirtied_during_the_wait_is_kept`, `test_an_undeletable_branch_warns_and_still_exits_0`, `test_remove_usage_errors_exit_2`, `test_remove_of_a_path_that_is_no_worktree_exits_1`, `test_a_label_workspace_is_kept_by_remove`, `test_world_notes_go_to_stdout_and_the_keep_reason_to_stderr`. Guard: `test_apply_still_keeps_a_pushed_unmerged_tree`.
- `Lab.make_env` drops `TUIOS_SOCKET`. `CheckVerbTest` gains `test_a_workspace_with_the_folder_name_and_no_path_keeps_it_outside_tuios_only` and `test_check_keeps_the_tree_when_a_herdr_list_does_not_answer` (subTests workspace, agent). The pins at :1263 (checkout path) and :1269 (label) stay.
- Prune pins that change: `test_check_passes_a_tree_merged_into_the_checked_out_branch_and_keeps_an_unmerged_one` (renamed; both keep `not pushed`, the merged one is remove once bench-base is pushed); the `--check` half of `test_a_worktree_merged_into_a_linked_worktree_branch…` (keep `not pushed`, remove once integration is pushed; the `--apply` half unchanged); `test_a_linked_branch_gives_no_credit_when_the_lane_list_cannot_be_read` (`cannot check`; the "no credit" text stays covered in list mode); `test_untracked_plan_files_of_a_merged_branch…` (push integration before `--check`); `test_the_verdict_matches_list_mode_for_merged_dirty_unmerged_and_squash_merged_trees` (renamed `test_check_verdicts_by_the_close_rules`, with a pushed unmerged row that is remove while list mode keeps it); `test_a_workspace_agent_or_open_lane_on_a_merged_clean_tree_does_not_keep_it` (split: a workspace with a checkout path, an agent and a process do not keep it; an open lane keeps it unless `--lane` names it); `test_check_without_exactly_one_path…` (gains the new shapes). The `PROC_ROOT` patches (:1240, :1250) and the direct calls (:1082-1085) follow the moved and added fields. Every `--apply` and list pin stays.
- Lane-resume pins that go through the real `--check`, changed here so that this phase ends green: in `EntrylessCloseTest`, the linked integration close with plan files (push fork or integration, drop the hand stub), the unmerged and squash-merged refusals (`not pushed`), the stale origin ref case, `test_prune_check_refusals_change_nothing`, `test_a_merge_check_that_cannot_run_refuses…` (stub `ls-remote`).

### Success Criteria

#### Automated Verification:

- [ ] **Test-verified**: the pushed module's tests pass (RED before the change: unknown file) — `python3 tests/parallel_tests.py test_worktree_pushed.py`
- [ ] **Test-verified**: the prune and lane-resume tests pass (GREEN before the change) — `python3 tests/parallel_tests.py test_herdr_worktree_prune.py test_herdr_lane_resume.py`
- [ ] **Test-verified**: the remove tests exist (presence; RED before the change) — `rg -n "class RemoveVerbTest" tests/scripts/test_herdr_worktree_prune.py`
- [ ] **Size-verified**: prune stays under 1000 lines (GREEN before the change) — `awk 'END { exit NR >= 1000 }' scripts/.local/bin/herdr-worktree-prune`
- [ ] **Lint-verified**: lint passes — `bash tests/lint.sh scripts/.local/lib/worktree_processes.py scripts/.local/lib/worktree_pushed.py scripts/.local/lib/worktree_git.py scripts/.local/lib/worktree_branches.py tests/scripts/test_worktree_pushed.py tests/scripts/test_herdr_worktree_prune.py tests/scripts/test_herdr_lane_resume.py`
- [ ] **Agent-run**: `ruff check --select E,W,F,I,N,B,UP,SIM,C4,RUF,C901 --line-length 120 scripts/.local/bin/herdr-worktree-prune`; no finding on a line this branch touched.

#### Manual Verification:

- [ ] N/A: the tests run the real script on scratch repos.

---

## Phase 4: The close path and the sweep's reading

### Overview

`herdr-lane-resume --close [--prune] <name|path>` removes the named lane's clean, pushed worktree, prints what it removed, and touches no other lane without `--prune`.

### Changes Required:

#### 1. Lane close

**File**: `scripts/.local/bin/herdr-lane-resume`
**Changes**:
- `remove_worktree wt main wait [lane]` runs `cd main && herdr-worktree-prune --remove wt --wait N [--lane name]` and passes both streams through. `prune_check_allows` takes an optional lane name. No name: no `--lane` argument.
- `close_lane` order:
  1. the wait value and the entry;
  2. a working agent in the tree: refuse, as today, whether or not the folder is there;
  3. folder gone (main checkout present or not): as today, close workspaces, drop the entry, print `removed lane entry <name>`; no prune unless `--prune` with the main checkout present;
  4. main checkout gone, folder present: exit 1, `main checkout <m> is gone, so <wt> cannot be judged; nothing changed`;
  5. the caller is inside the tree: refuse, nothing changed;
  6. `--check --lane`: a keep refuses with its reason;
  7. close workspaces, wait for agents;
  8. `remove_worktree`; on failure exit 1 with the prune's reason, then `the workspaces are closed and the lane entry is kept; rerun herdr-lane-resume --close <name>`;
  9. `lanes.py remove`, then print `removed lane entry <name>`;
  10. with `--prune` only: `herdr-worktree-prune --apply`, whose exit code is the script's.
- `refuse_caller_inside <wt>` runs: `caller_dir=$(pwd -P 2>/dev/null) || caller_dir=""`. Empty (a removed directory) counts as not inside. It never falls back to `$PWD`, never changes directory and matches whole path components.
- `entryless_close`: today's checks first (folder, linked worktree, worktree top, workspace open, working agent), then steps 5 to 8 without lane and entry, then 10. Its no-workspace message and a failed removal name `herdr-worktree-prune --remove <path>`, run in the main checkout.
- The agent wait's warning drops "; the prune will keep it". One wait value covers agents, then processes, so a stuck close takes at most twice `HERDR_LANE_CLOSE_WAIT`; the header says so.
- `--prune` comes before the name only; any other shape is a usage failure. Header and usage text follow.

#### 2. Sweep and wake-limited text

**Files**: `scripts/.local/bin/herdr-lane-sweep`, `scripts/.local/bin/herdr-wake-limited`
**Changes**: the sweep's `close_lane` takes the lane. Exit 0 is `closed <name>`. Nonzero is `kept <name>: <reason>`, unless the entry AND the worktree folder are gone: `closed <name> (<detail>)`. The comment and both docstring paragraphs on the old behavior are replaced. In herdr-wake-limited only the docstring (:57-59) changes: a close that is killed keeps the worktree and the entry, and the next sweep tries again.

#### 3. Tests

**Files**: `tests/scripts/test_herdr_lane_resume.py`, `tests/scripts/test_herdr_lane_sweep.py`
**Changes**:
- Stubs: the prune stub execs the real prune for `--check` and `--remove` when `$STATE_DIR/real-prune` exists (`EntrylessCloseTest` and the new class). Otherwise `--check` prints `check-verdict.json` (default: remove), and `--remove` is recorded with its args and the lane names, removes the folder, or prints a reason and exits 1 when `remove-keeps` exists. `--apply` is recorded; `prune-fails` exits 3. The close stub also empties `workspaces.json`.
- `CloseRemovalTest`, with the real prune, a bare origin, a fake herdr and a fake lane file: `test_close_removes_a_dropped_pushed_lane_and_prints_path_branch_and_entry`, `test_close_removes_a_lane_merged_into_an_integration_branch`, `test_a_dirty_lane_is_kept_and_nothing_changes`, `test_an_unpushed_lane_is_kept_and_nothing_changes`, `test_a_lane_whose_remote_branch_was_deleted_is_kept`, `test_another_merged_lane_is_left_alone`, `test_prune_flag_also_removes_the_other_merged_lane`, `test_a_caller_inside_the_worktree_is_refused`, `test_a_pane_process_that_exits_after_the_close_does_not_keep_the_tree` (holder `sleep 2`, wait 10, exit 0), `test_a_process_that_stays_keeps_tree_and_entry_exits_1_and_a_rerun_closes`, `test_a_second_lane_entry_on_the_path_refuses_before_any_workspace_closes`, `test_a_stashed_or_locked_lane_refuses_with_its_reason` (subTests), `test_prune_after_the_name_or_twice_is_a_usage_error`, `test_a_label_only_workspace_under_plain_herdr_refuses_and_closes_nothing` (both workspaces, tree and entry still there), `test_a_caller_in_a_removed_directory_still_closes` (exit 0, tree gone, no stderr line matches `herdr-lane-resume: line [0-9]`; bash's own getcwd warnings, `shell-init:`, `chdir:` and `job-working-directory:`, are allowed).
- `CloseTest` guard: `test_a_gone_folder_with_a_working_agent_refuses_and_changes_nothing`.
- `CloseTest` pins move to the new order (check, close, `--remove … --lane NAME` with the entry still present, entry gone, no `--apply`): `test_close_closes_the_workspace_then_removes_the_entry_then_prunes` (renamed `…then_removes_the_worktree_then_the_entry`), `test_close_under_tuios_closes_through_herdr_api`, `test_label_only_workspace_is_closed_under_tuios_only` (its plain-herdr half first recreates the folder and gets a herdr keep verdict from the stub: exit 1, no events, entry kept), `test_workspace_with_a_null_label_is_still_closed`, `test_poll_waits_for_a_non_claude_agent_and_warns_when_it_stays`, `test_working_agent_in_a_sibling_folder…`, `test_workspace_checkout_through_a_symlink_is_closed`, `test_a_leading_zero_wait_is_read_as_decimal`, `test_failed_workspace_close_keeps_the_entry_and_prunes_nothing`, `test_agent_that_never_leaves_warns_then_removes_and_prunes` (now warns, keeps, exits 1, entry kept), `test_gone_worktree_still_removes_the_entry_and_prunes` (no prune), `test_non_claude_working_agent_does_not_refuse_close`, `test_prune_exit_code_is_the_script_exit_code` (with `--prune`). `test_gone_main_checkout_removes_the_entry_and_runs_no_prune` becomes `test_gone_main_checkout_with_a_folder_present_refuses_and_changes_nothing` beside the guard `test_gone_main_checkout_and_gone_worktree_removes_the_entry`.
- The other `EntrylessCloseTest` pins follow: closes by name and by path, failed workspace close, prune exit code (with `--prune`), idle claude, no workspace, failed poll after close, two workspaces, one linked match, `test_close_by_path_with_an_entry_uses_the_entry` (push fork). The subtests of :826, which close through the real prune, each get their own tree, branch and workspace from a helper `add_pushed_fork(<name>)`.
- Sweep: the pin at :425 becomes `test_a_close_that_fails_with_the_entry_gone_but_the_worktree_present_is_kept` (`kept lane-a: prune stuck`). New: `test_a_close_that_fails_with_entry_and_worktree_gone_is_closed_with_the_detail`, `test_a_kept_close_is_never_printed_as_closed`. Every other sweep pin stays.

#### 4. Change note

**Files**: `docs/changes/` (one new note for item 3 and the generated pages)
**Changes**: the main session writes it, covering Phases 3 and 4; kind `fix`, test `test_close_removes_a_dropped_pushed_lane_and_prints_path_branch_and_entry`.

### Edge Cases

| Case | Behavior |
|---|---|
| Rerun after the tree is gone | entry dropped, exit 0 |
| Process list unreadable | no wait; kept as `cannot check` |
| The tree vanishes during `--remove` | exit 1, `the worktree entry is gone`; a rerun takes the folder-gone path |
| `lanes.py remove` fails after the tree went | nonzero, entry stays, the next close or sweep drops it |
| Plain herdr, a workspace only carries the folder's name | refused before any close; the user closes or renames it, then reruns. Under tuios the close closes it |
| A herdr list does not answer at `--check` | refused, `cannot check`; nothing changed |
| Gone folder, working agent | refused, as today |
| Caller's directory was removed | not inside; the close goes on. If it was in the tree, the caller's shell counts as a process there and the removal keeps the tree |
| Network down | `--check` fails; nothing changed |
| Two sessions close one lane | the loser exits 1; its sweep line reads closed only when folder and entry are gone |
| Fresh lane, no commit, tip on origin | pushed, so an explicit close removes it; the sweep still keeps it |
| A commit in the last instant | survives: a branch ref is deleted only when merged and only against its old value |

### Success Criteria

#### Automated Verification:

- [ ] **Test-verified**: the close, sweep and prune tests pass — `python3 tests/parallel_tests.py test_herdr_lane_resume.py test_herdr_lane_sweep.py test_herdr_wake_limited.py test_herdr_worktree_prune.py test_worktree_pushed.py`
- [ ] **Test-verified**: the close tests exist (presence; RED before the change) — `rg -n "class CloseRemovalTest" tests/scripts/test_herdr_lane_resume.py`
- [ ] **Test-verified**: the neighbors pass (GREEN before the change) — `python3 tests/parallel_tests.py test_herdr_worktree.py test_herdr_worktree_watch.py test_herdr_phase_change.py`
- [ ] **Lint-verified**: lint passes — `bash tests/lint.sh tests/scripts/test_herdr_lane_resume.py tests/scripts/test_herdr_lane_sweep.py`
- [ ] **Scope-verified**: no stale name is left, no match — `rg -n -e TREE_STATE_CHECKS -e OCCUPANCY_CHECKS -e "the prune will keep it" scripts/.local`
- [ ] **Agent-run**: each new `CloseRemovalTest` test fails on the scripts of `d3355f7c6`, guards named; the list is recorded.

#### Manual Verification:

- [ ] N/A: the tests run the real scripts on scratch repos; a live close is ruled out by the Constraints.

**Size estimate, Phases 1 to 4**: product +420/-140 (about 60 of each is the process move), tests +800/-150. More than twice that stops for a report before review.

---

## Phase 5: Close pass

### Overview

`/close-branch` over the whole branch diff.

### Success Criteria

#### Automated Verification:

- [ ] **Test-verified**: the touched test files pass — `python3 tests/parallel_tests.py test_toolkit_paths.py test_worktree_pushed.py test_herdr_lane_resume.py test_herdr_worktree_watch.py test_herdr_wake_limited.py test_herdr_lane_sweep.py test_herdr_worktree.py test_herdr_worktree_prune.py test_herdr_phase_change.py`
- [ ] **CI-verified**: the GitHub script-tests run on the final pushed hash is green.
- [ ] **Agent-run**: every reviewer finding is fixed, shown wrong, or put to the owner; the fix-diff gate passed; every acceptance criterion maps to a test or is retired; concentration counts are stated; the recap is delivered.

#### Manual Verification:

- [ ] N/A: `/verify-branch` runs the branch-end checks.

## Plan Deviations

- The test stub changed from a `herdr-api agent list` stderr stub to a `python3` shim; no acceptance criterion changes.
- Phase 3 adds `scripts/.local/lib/worktree_plan_files.py` (plan-file helpers moved out of prune to keep it under 1000 lines; `untracked_plan_files` and `delete_plan_files` take the tree and derive the plan folder through `plan_folder`); no acceptance criterion changes.
- Phase 3 moves `Process`, `PROC_ROOT` and `LSOF_TIMEOUT_SECONDS` to `worktree_processes`; tests patch them there; no acceptance criterion changes.

## Out of Scope

Ignored files and skip-worktree edits; the rules of `--apply`, `--branches` and list mode; killing lingering processes; timeouts on `herdr-worktree`'s fetches.

## Refactor Candidates

`close_lane` and `entryless_close` gather workspaces and agents the same way; `herdr-lane-sweep` has its own merged rule beside `merged_into`. Not part of this plan.

## Testing Strategy

The real scripts run by subprocess on scratch repos with bare origins, a fake herdr and a fake lane file. A case table lives at one layer: pushed cases in `test_worktree_pushed.py`, keep cases in the prune tests, the close in `CloseRemovalTest`.

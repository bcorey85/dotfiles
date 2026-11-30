# A coder's discard of uncommitted edits is denied

> Research: ./02-research.md (goal-blind, produced before design began)
> Decisions: ./03-decisions.md (the design-resolution ledger)
> Date: 2026-11-29

## Summary

The git discipline gate denies a coder's `git restore <paths>` or `git checkout <paths>` when a named file holds uncommitted edits, and its texts send the coder to Edit. Clean files, deleted files and every other caller keep today's behavior.

## Phase Status

- [x] Phase 1: The discard rule (risk: low)
- [x] Phase 2: Close pass — /close-branch parallel review, one fix, fix-diff gate, recap (risk: high)

## Decisions

1. The read — `git ls-files -m` less `git ls-files -d`, over the call's pathspecs, in its folder, 5 s timeout.
2. Where it lives — the gate, over `git_destructive_calls.pathspecs_of`.
3. Other worktree forms — `restore -s <tree>` and `checkout -m|--merge|--theirs|--ours|-p -- <paths>` are denied on a dirty file too.
4. Bare `git checkout <one path>` — denied when the path is dirty; branch creation and `--detach` skipped. Trade-off: a branch that shares a dirty path's name is denied.
5. Cannot tell — deny, and the text names the cause.
6. Order — index deny over all calls first, then the discard deny, both before rule 7.
7. Texts — two constants that share one way-out sentence.
8. A deleted path — passes.
9. An unplaced bare-word `checkout` — denied; the text gives `git -C <dir> ...` as the way through.
10. Left-out forms — still pass (`## Constraints`).
11. AC7 limit — AC7 holds in a folder the gate can read; in an unread folder the deny text says to rerun with a literal folder.
12. Another work tree — denied with its own cause (`--work-tree`).
16. The path denies are removed — only the `--work-tree`, unplaced and failed-read denies stay.
17. The failed-read deny names the rerun — its text gives `git -C <dir> ...` once the folder exists.
18. The nine review asks — the `--work-tree` deny stays as it is; the eight WEAK test findings stay unfixed.

## Approaches Considered and Not Taken

- `git status --porcelain` or `git diff HEAD` as the read: denies staged-equal files that lose nothing, and `diff HEAD` fails on an unborn HEAD.
- `git diff --quiet` per path: rewrites the index from a hook while other sessions stage.
- Matching pathspecs in Python: reads git's globs and magic wrongly.

## Constraints

- Edit only `claude/.claude/scripts/gates/git_discipline_gate.py` and `tests/scripts/test_git_discipline_gate.py`. No lib module, no other gate, no `review/handback.py`.
- Python 3.10; complexity cap 10 per function.
- No full suite and no lint run on this machine; GitHub's script-tests run covers both.
- An empty pathspec list makes `ls-files -m` list the whole tree (exercised), so it is never run with one.
- `ls-files -m` never rewrote the index and works with `index.lock` held (exercised, git 2.56.1).
- Coders work in linked worktrees, which rule 7 exempts; this rule does not.
- Named and left out, no sighting: paths from a runner (`xargs git checkout --`, `xargs git restore`), `git checkout-index -f`, `--pathspec-from-file`, `-p` with no path, `restore <path> --`, the `--git-dir` base, a path word with an escape, a joined redirection or an expansion other than a glob, aliases, assume-unchanged files. They still pass (ruled, decision 10).

## External Contracts

- Hook deny through `DenyError` (exercised by the existing tests); unchanged.
- `git ls-files -m|-d -- <pathspecs>` exits 0 with an empty list on an unborn HEAD, and non-zero outside a repo (exercised). `git_output` gives None on a failure or timeout.

## Approach

| Need | Use |
|---|---|
| Pathspecs of a call | `git_destructive_calls.pathspecs_of` (`lib/git_destructive_calls.py:119`) |
| Branch creation or detach | `git_destructive_calls.creates_or_detaches` (same file, :150) with `SWITCH_VALUE_LETTERS["checkout"]` |
| Words before `--` | `options_before_separator` |
| Git read | `script_utils.git_output(cwd, *args, timeout=)` (`lib/script_utils.py:362`) |
| Call folder and placement | `GitCall.directory`, `GitCall.placed` |
| Test helpers | `GateCaseBase.repo_on`, `run_command`, `assert_denied`, `assert_allowed`; `merge_fixtures.git`, `write_and_commit` |

## Dependencies

- External packages: none.
- Internal modules: the table above.

## Implementation Plan

## Phase 1: The discard rule

### Overview

Add the discard half of rule 6, change the two texts, and test each form.

### Changes Required:

**1. `claude/.claude/scripts/gates/git_discipline_gate.py`.**

Docstring, rule 6: add that it also covers a `restore` or `checkout` of paths whose tracked files hold uncommitted edits (read before the command runs; a file deleted from the work tree passes), with the left-out forms of `## Constraints` in one clause. In `checkout_writes_index`, the docstring's "pass" becomes "write no index".

Constants:
- `CODER_WAY_OUT = "To undo your own edit, reverse it with Edit; when Edit cannot, report the file to your caller."`
- `CODER_INDEX_DENIED`: the "To discard worktree edits, ..." sentence becomes `CODER_WAY_OUT`. The rest stays exactly.
- `CODER_DISCARD_DENIED`: template `"[git-discipline-gate] a coder may not discard uncommitted work: {cause}. An earlier call may have written it. "` plus `CODER_WAY_OUT`.
- `LS_FILES_TIMEOUT_SECONDS = 5`.

Functions:
- `discarded_paths(call)`, after `writes_index`: a list, empty when nothing can be discarded.
  - `restore`: `pathspecs_of(call)`.
  - Not `checkout`, or a `checkout` that `creates_or_detaches`: `[]`.
  - Any other `checkout`: `pathspecs_of(call)`.
- `edited_files(folder, paths)`, beside it: the sorted names `ls-files -m -- <paths>` lists and `ls-files -d -- <paths>` does not. None as soon as one read is None. Its docstring says never to call it with no paths, and why `ls-files`.
- `check_coder_discard(call)`, beside `check_coder_index`, early returns, with a comment that it fails closed on purpose:

| Condition, in order | Result |
|---|---|
| no paths | return |
| `call.work_tree` | deny, cause: this call names another work tree (`--work-tree`), which the gate does not read |
| `not call.placed` | deny, cause: the gate cannot tell which folder this call runs in; rerun it alone with a literal folder, unquoted (`git -C <dir> ...`) |
| `edited_files` is None | deny, cause: git could not list the changes of the named paths; when this command creates the folder, run this call in its own call, `git -C <dir> ...`, after the folder exists |
| list not empty | deny, cause: `<first name>` holds uncommitted changes |
| list empty | return |

- `check_coder_index`: keep the `writes_index` check over all calls first, then run `check_coder_discard` on each call. Update its docstring. `run` stays.

**2. `tests/scripts/test_git_discipline_gate.py`.**

In `test_coder_index_writes_denied`, replace the "To discard worktree edits" `assertIn` with the literal way-out sentence, plus `assertNotIn("git restore", reason)` and `assertNotIn("git checkout", reason)`.

New class `CoderDiscardTest(GateCaseBase)`. Fixture repo on `feature`: committed `f`, `clean`, `gone`, `staged`, `both`, `sub/f`; branches `other` and `both`; then `f`, `both` and `sub/f` edited, `staged` edited and added, `gone` unlinked. New tests compare literal text, not a constant.

| Test | Commands (agent_type `coder` unless named) | Expects | RED before |
|---|---|---|---|
| `test_a_discard_of_a_dirty_file_is_denied` | `git checkout -- f`, `git restore f`, `git restore --worktree f`, `git restore -W f`, `git restore -p f`, `git restore -s HEAD f`, `git checkout -m -- f`, `git checkout --merge -- f`, `git checkout --theirs -- f`, `git checkout --ours -- f`, `git checkout -p -- f`, `git checkout f`, `git checkout --theirs f`, `git checkout both`, `cd sub && git restore f`, `git -C sub checkout f`, `git restore sub`, `git restore gone f`, `git restore .` | deny; starts `[git-discipline-gate] a coder may not discard uncommitted work`, names the file, holds the way-out sentence, no `git restore` or `git checkout` | every form passes, `git restore .` gives rule 7's text |
| `test_a_discard_that_loses_nothing_passes` | `git checkout -- clean`, `git restore clean`, `git restore --worktree clean`, `git restore -p clean`, `git checkout clean`, `git restore staged`, `git restore untracked-name`, `git checkout other`, `git checkout HEAD --`, `git checkout other --`, `git checkout -b f`, `git checkout --detach f`, `git -C <literal repo path> checkout other` | pass | guards scope |
| `test_a_path_deleted_from_the_work_tree_passes` | `git restore gone`, `git checkout -- gone`, `git checkout gone` | pass | guards scope |
| `test_the_main_session_and_other_agents_may_discard` | agent_type None and `reviewer`: `git checkout -- f`, `git restore f`, `git restore --worktree f`, `git restore -p f`, `git checkout f` | pass | guards scope |
| `test_every_coder_type_is_held` | `coder-deep`, `backend-coder`, `frontend-coder`: `git restore f` | deny | passes |
| `test_what_the_gate_cannot_read_is_denied_with_its_cause` | `cd $D && git restore f`, `cd $D && git checkout other`, `git status && cd sub && git checkout other` (folder cause, names `git -C <dir> ...`), `git -C "<repo>" checkout other` (folder cause, says unquoted); `git -C missing restore f`, `git restore ../../outside` (read cause). `cd $D && git checkout -b x` and `echo f \| xargs git checkout --` | deny, cause text; the last two pass | the denied ones pass |
| `test_the_index_text_comes_first` | `git restore --staged f`, `git checkout HEAD -- f`, `git restore f && git add f` (index text); `git restore . && git stash` (discard text) | deny | the last gives the stash text |
| `test_a_discard_under_another_work_tree_is_denied` | a clean file in the cwd, an edited file under `--work-tree`: `git --work-tree=<other> restore clean` | deny, cause names another work tree | passes |
| `test_a_call_under_another_work_tree_that_discards_nothing_passes` | `git --work-tree=<other> checkout -b x`, `git --work-tree=<other> checkout --detach` | pass | guards scope |
| `test_a_clean_discard_before_a_dirty_one_is_denied` | `git restore clean && git restore f` | deny | passes |
| `test_a_quoted_path_and_a_trailing_redirection_or_echo_are_read` | `git restore "my file"`, a trailing `2>/dev/null`, `2>&1` or `&& echo ok` | dirty denied, clean passes | passes |
| `test_the_edited_names_are_sorted` | `script_utils.git_output` patched to list `z` then `a`: `edited_files` | `["a", "z"]` | AttributeError |
| `test_a_linked_worktree_is_held` | dirty tracked file in a `git worktree add` tree: `git restore f` | deny | passes |
| `test_a_failed_read_is_none_and_the_read_is_timed` | `script_utils.git_output` patched, `edited_files` called in process: once to None, once to a list for `-m` and None for `-d` | None both times; `timeout=5` passed in every call | AttributeError |

**Size estimate:** 50 gate lines, 100 test lines.

### Success Criteria:

#### Automated Verification:

- [x] **Test-verified**: the test file passes, the new class and the changed index assertion included - `test -n "$(rg -l 'class CoderDiscardTest' tests/scripts/test_git_discipline_gate.py)" && systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=4G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_git_discipline_gate.py`
- [x] **Test-verified**: the old sentence is absent from the gate and the tests - `test -z "$(rg --hidden -l 'To discard worktree' claude tests)"`
- [x] **Agent-run**: the new class fails on the old gate: check out base `32ddbe512` of `claude/.claude/scripts` into the scratchpad with `git archive`, run the test file's `CoderDiscardTest` with `HOOK_SCRIPTS_DIR` set to its `gates` folder, and report which tests fail.
- [x] **CI-verified**: the GitHub script-tests run on the pushed hash is green (full suite and lint).

#### Manual Verification:

- [ ] N/A: the tests run the real hook by subprocess.

#### Acceptance Criteria:

`docs/plans/git-gate-coder-rule-1129/acceptance-criteria.md`

## Phase 2: Close pass

`/close-branch` over the whole branch diff.

### Success Criteria:

#### Automated Verification:

- [x] **Test-verified**: the gate's tests pass on the final tree - `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=4G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_git_discipline_gate.py`
- [x] **CI-verified**: the GitHub script-tests run on the final pushed hash is green.
- [x] **Agent-run**: every reviewer finding is fixed, shown wrong, or put to the owner; the fix-diff gate passed; every acceptance criterion maps to a test or is retired; the recap is delivered.

#### Manual Verification:

- [ ] N/A: `/verify-branch` runs the branch-end checks.

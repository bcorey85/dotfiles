# Design Decisions — herdr-lane-scripts-1129

> Research: ./02-research.md
> Status: 21/21 resolved

## Queue

- [x] D1. DP-A lane base behind its upstream — from backend-architect
- [x] D2. DP-B `--base` given — from backend-architect
- [x] D3. DP-C item 2 warning without `--base` — from backend-architect
- [x] D4. DP-D meaning of pushed — from backend-architect
- [x] D5. DP-E merged only into an unpushed local integration branch — from backend-architect
- [x] D6. DP-F untracked docs/plans/<lane>/ files — from backend-architect
- [x] D7. DP-G local branch after removing an unmerged pushed lane — from backend-architect
- [x] D8. DP-H a keep verdict — from backend-architect
- [x] D9. DP-I order — from backend-architect
- [x] D10. DP-J mechanism — from backend-architect
- [x] D11. DP-K other lanes — from backend-architect
- [x] D12. DP-L caller inside the named tree — from backend-architect
- [x] D13. DP-M tree still occupied after the close — from backend-architect
- [x] D14. DP-N item 4 — from backend-architect
- [x] D15. DP-O stderr at herdr-lane-resume:105 and herdr-worktree-watch:79 — from backend-architect
- [x] D16. Keeps beyond clean and pushed — from the lane session
- [x] D17. Main checkout gone, worktree folder present — from backend-architect (design gap)
- [x] D18. Workspace with the folder name and no checkout path — from plan review round 1
- [x] D19. Gone folder with a working agent — from plan review round 1
- [x] D20. Caller in a removed directory — from plan review round 1
- [x] D21. Shape of the kept line — from plan review round 2

## Resolved

### 1. DP-A lane base behind its upstream
- **Choice:** behind only: base on the fetched upstream tip and print one line that names the upstream and the count; ahead and behind: refuse before the sweep, the claim and any change, naming both counts, the upstream and `--base <upstream>` / `--base HEAD`; ahead only or equal: as today; no upstream, detached or `.` upstream: as today, silent; `[gone]`: one note, as today; a failed fetch: warn and compare with the last known ref. It applies to every run that still starts from HEAD after the default-branch rule (a lane, or a run with no origin/HEAD). An explicit `--base` is never moved or refused for being behind.
- **Reasoning:** Done when 1 allows both outcomes; behind only holds no local work, and the incident (behind and ahead) must not drop unpushed commits. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** always refuse (a hand step for a case with nothing to lose); always the upstream tip (drops the caller's unpushed commits); warn only (fails Done when 1).
- **Trade-off accepted:** a lane start now fetches once.

### 2. DP-B `--base` given
- **Choice:** fetch origin's default branch, count `<base>..origin/<default>`, print the count and the base on stderr when above zero, create as before, print nothing at zero; failed fetch: warn and compare with the last known ref; origin with no origin/HEAD: one `not checked` note; no origin: silent; a base that does not resolve: fail before the sweep.
- **Reasoning:** Done when 2 says the worktree is still made and the empty case prints nothing. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** moving the base (overrides an explicit choice); refusing (fails Done when 2).
- **Trade-off accepted:** one fetch per `--base` run.

### 3. DP-C item 2 warning without `--base`
- **Choice:** no.
- **Reasoning:** Done when 2 names `--base`; every integration-branch lane would print noise. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** warn always (noise hides the real warning).
- **Trade-off accepted:** a HEAD base behind only origin's default prints nothing.

### 4. DP-D meaning of pushed
- **Choice:** the tip is on, or an ancestor of, a head that `git ls-remote --heads origin` lists now and whose object is local, after the default branch and the lane's own branch are fetched by name; any failed step keeps the tree. Subprocess timeouts on every network call.
- **Reasoning:** a remote-tracking ref outlives a deleted remote branch, so it would let a close remove the only copy. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** own upstream (wrong for odd or missing upstreams); any local refs/remotes/origin ref (stale refs claim a push that is gone).
- **Trade-off accepted:** no close while offline.

### 5. DP-E merged only into an unpushed local integration branch
- **Choice:** keep the tree: not pushed.
- **Reasoning:** the lane brief: a close never removes a branch with commits that are not pushed. `--apply` keeps its own merged rule unchanged. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** remove as today (commits with no remote copy).
- **Trade-off accepted:** test_herdr_lane_resume.py:648 pushes the lane branch or the integration branch.

### 6. DP-F untracked docs/plans/<lane>/ files
- **Choice:** unmerged branch: a dirty tree, kept. Merged branch: deleted with the tree, as today. The condition is explicit in the code that judges and in the code that deletes.
- **Reasoning:** the files exist nowhere else and the brief bans removing a dirty tree; the merged case is shipped behavior with its own test. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** delete for a pushed unmerged branch (silent loss).
- **Trade-off accepted:** a dropped lane with untracked plan files needs a hand step.

### 7. DP-G local branch after removing an unmerged pushed lane
- **Choice:** keep the ref and print `branch <b> kept (not merged)`; a merged branch is deleted as today.
- **Reasoning:** Done when 3 asks for the worktree only. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** delete the ref (a local ref for nothing in return is the cheapest undo).
- **Trade-off accepted:** stale local branches stay.

### 8. DP-H a keep verdict
- **Choice:** refuse before any workspace closes, on both paths; change nothing, exit 1, print the reason.
- **Reasoning:** a dirty lane keeps its session so that the work can be finished; entry-less closes already do this. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** close the workspace, drop the entry and leave the tree (today: a stranded tree with no handle).
- **Trade-off accepted:** the sweep reports `kept <lane>: <reason>` for such a lane.

### 9. DP-I order
- **Choice:** verdict, close workspaces, wait, full re-check, remove the tree, then drop the entry.
- **Reasoning:** the entry is the retry handle; a crash or a kept tree leaves it. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** entry first (a crash strands the tree).
- **Trade-off accepted:** the order pin, the prune-fails pin and the sweep's entry-gone reading change.

### 10. DP-J mechanism
- **Choice:** a `herdr-worktree-prune --remove <path>` verb over recheck/remove_one, with the pushed test in a new module under scripts/.local/lib; `--check` is judged by the same close rules. `--apply` and `--branches` keep the merged-only rules. herdr-worktree-prune stays under 1000 lines.
- **Reasoning:** one chain of checks, one fresh-world re-check, no second copy of the rules in bash. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** an extra flag on --check (a read verb that removes); a new script (copies start_up and the chain).
- **Trade-off accepted:** a verb more.

### 11. DP-K other lanes
- **Choice:** `--close [--prune] <name|path>`: with the flag, today's whole-checkout prune runs after the close. No script caller passes it.
- **Reasoning:** Done when 3: no other lane unless a flag asks. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** no flag.
- **Trade-off accepted:** merged worktrees of other work are collected only on request.

### 12. DP-L caller inside the named tree
- **Choice:** refuse up front, changing nothing.
- **Reasoning:** the removal cannot succeed. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** close then keep.
- **Trade-off accepted:** none.

### 13. DP-M tree still occupied after the close
- **Choice:** keep tree and entry, exit nonzero, print the reason and the rerun. Entry-less: the no-workspace message names `herdr-worktree-prune --remove <path>`.
- **Reasoning:** the entry is the handle on the entry path; the verb is the handle on the other. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** allow an entry-less close with no workspace (widens what a bare path removes).
- **Trade-off accepted:** none.

### 14. DP-N item 4
- **Choice:** `os.environ.setdefault("MISE_OFFLINE", "1")` at import in tests/scripts/toolkit_paths.py (covers both entry routes), and both `2>&1` sites fixed.
- **Reasoning:** the harness line is what Done when 4 asks for; the stderr merge is the defect that the failure exposed. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** harness only (product bug stays); scripts only (mise timeouts still slow the run); export in the scripts (changes the user's tools).
- **Trade-off accepted:** none.

### 15. DP-O stderr at herdr-lane-resume:105 and herdr-worktree-watch:79
- **Choice:** one sourced helper under scripts/.local/lib captures stdout and stderr apart: failure text as today, no stderr printed on success.
- **Reasoning:** keeps the pinned failure texts and stays quiet in polls. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** pass stderr through (repeats in polls, loses the logged reason).
- **Trade-off accepted:** a temp file or descriptor juggling in bash 3.2 form.

### 16. Keeps beyond clean and pushed
- **Choice:** a clean, pushed lane is kept, with its reason printed and a nonzero exit, when it has a stash entry on its branch, is locked, detached or on the default branch, holds a submodule or an ignored nested repository, the caller's shell is inside it, a process or agent is still in it after the close, or another lane's entry names the same path. Two conditions: the process keep waits a bounded time for the closed pane's own processes to exit before it judges, with a test, so a normal close still removes the tree; every keep exits nonzero with its reason, so a kept lane never reads as closed.
- **Reasoning:** Ruled by agent-evals-c3-owner, 2026-11-29, on the lane session's ask; the lane brief's rule that a wrong close loses work.
- **Alternatives rejected:** drop the stash keep only (a stash is unpushed work that a close would leave with no visible branch folder).
- **Trade-off accepted:** such a lane needs a hand step before it closes.

### 17. Main checkout gone, worktree folder present
- **Choice:** `--close` refuses: exit 1, the entry is kept, the message says the tree cannot be judged. Main checkout and folder both gone: the entry is dropped, as today.
- **Reasoning:** any unknown keeps the tree, every keep exits nonzero (D16), and the sweep already keeps such a lane. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** drop the entry and exit 0 as today (a kept tree that reads as closed).
- **Trade-off accepted:** such a lane closes only after its folder is removed by hand.

### 18. Workspace with the folder name and no checkout path
- **Choice:** under plain herdr, `--check` refuses it up front: a `check_herdr_label` that shares check_herdr's label predicate is part of `--check` unless TUIOS_SOCKET is set (there the close closes a label match). check_herdr stays whole, so `--apply` order and texts stay. `--check` also refuses when a herdr list does not answer.
- **Reasoning:** a plain-herdr close never closes such a workspace, so the keep is known before anything closes (D8). Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** keep after the close (the lane loses its workspace and every rerun keeps the tree).
- **Trade-off accepted:** such a lane needs a hand step before it closes.

### 19. Gone folder with a working agent
- **Choice:** the working-agent refusal comes first, as today, then the gone-folder branch.
- **Reasoning:** a close never ends a working agent. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** gone-folder branch first (closes the workspace of a working agent).
- **Trade-off accepted:** none.

### 20. Caller in a removed directory
- **Choice:** an unreadable working directory counts as not inside the tree, with no error line from the script; bash's own getcwd warnings (`shell-init:`, `chdir:`, `job-working-directory:`) stay, as today. Widened after round 2.
- **Reasoning:** a removed directory lies in no live worktree, and the sweep supports that caller. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** refuse (breaks a close that works today).
- **Trade-off accepted:** none.

### 21. Shape of the kept line
- **Choice:** `Wording` holds a whole-line template for `kept`, one per verb, and the stream.
- **Reasoning:** the two verbs' lines differ in structure, so a prefix cannot give both. Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines.
- **Alternatives rejected:** a branch on the stream flag (two facts in one).
- **Trade-off accepted:** none.

### 22. Phase 1 cap-reached review findings
- **Choice:** all 8 findings of the Phase 1 cap-reached review are accepted. Condition on the test smell (the dead fixture in test_herdr_lane_resume.py): the test at lines 364-373 is deleted only after confirming that all its assertions are in the kept test. Standing ruling for the rest of this run: cap findings that stay inside the ticket's Done when lines are fixed with no ask.
- **Reasoning:** Ruled by agent-evals-c3-owner (the orchestrating session that started this lane), 2026-11-29. Session-ruled, none user-ruled; not the user.
- **Alternatives rejected:** none recorded.
- **Trade-off accepted:** none.

### 23. Phase 2 review findings
- **Choice:** (1) the edit to herdr-lane-sweep (origin_branch_names) is reverted to its committed text; the short-name fetches at herdr-lane-sweep:132 and herdr-worktree-prune:678 stay out of scope and unfixed. (2) test_a_missing_compared_ref_after_a_failed_fetch_says_so_and_goes_on is dropped only if the not-checked-note test makes every one of its assertions. (3) The over-long header comment line in herdr-worktree is rewrapped to the file's comment width, same words.
- **Reasoning:** Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines. Session-ruled, not user-ruled.
- **Alternatives rejected:** none recorded.
- **Trade-off accepted:** none.

### 24. Phase 4 size
- **Choice:** the Phase 1 to 4 size of product +829/-298 and tests +1451/-89 is accepted and Phase 4 goes on to review. Review and close fixes may reach product +900/-330; past that, cut or stop before adding.
- **Reasoning:** Ruled by session agent-evals-c3-owner, 2026-11-29. Session-ruled, not user-ruled.
- **Alternatives rejected:** none recorded.
- **Trade-off accepted:** none.

### 25. Phase 4 final fix pass
- **Choice:** (a) the fix-launch packet's critical-blocker was a loop fault: the work tree holds the stub and test_entryless_close_closes_a_workspace_opened_during_the_check in tests/scripts/test_herdr_lane_resume.py, and the file's test run passes it. (b) One test was added to tests/scripts/test_herdr_lane_sweep.py beside the entry-and-worktree-gone close test: a close that exits non-zero with the entry present and the worktree folder gone prints `kept <name>: <detail>`. (c) Comments in herdr-lane-resume (line 22 and near 264) and herdr-lane-sweep (244) are rewrapped to the file's comment width, same words; herdr-wake-limited:58 was already at width and is unchanged. (d) The edit of docs/changes/notes/2026-11-24-herdr-lane-resume-close-closes-a-merged-lane-that.md (it names the renamed test) is right and stays.
- **Reasoning:** Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines. Session-ruled, not user-ruled.
- **Alternatives rejected:** none recorded.
- **Trade-off accepted:** none.

### 26. Close pass test size
- **Choice:** tests may grow to +1850 lines from d3355f7c6. All 22 under-pinned promises of the close pass are pinned in test files; the two product fixes stay inside the +900/-330 cap of decision 24. The tests that guard lost work come first. Past +1850 the loose-assertion fixes are merged or dropped, and what is left is listed in the report.
- **Reasoning:** Ruled by session agent-evals-c3-owner, 2026-11-29. Session-ruled, not user-ruled.
- **Alternatives rejected:** hold +1600 and pin only the first six.
- **Trade-off accepted:** none.

### 27. Close pass rulings
- **Choice:** (1) the wait values (`--wait` and HERDR_LANE_CLOSE_WAIT) take at most 6 digits, so a huge number is refused in place of overflowing. (2) a leftover folder of a half-finished removal stays refused; the message names the recovery. (3) the spec's deviation line on the plan-file helpers names what the code takes: the tree.
- **Reasoning:** Ruled by the lane session (fix/herdr-scripts-batch), 2026-11-29, inside the Done when lines. Session-ruled, not user-ruled.
- **Alternatives rejected:** none recorded.
- **Trade-off accepted:** none.

### 28. Plan files of a close, check lists, branch warning
- **Choice:** (R3, as amended) under the close rules (--check, --remove) with the branch merged: when the closing lane has an entry for exactly this tree, its untracked plan files go only when the entry's `base_commit` is known and differs from the branch tip (no `base_commit`, or a tip equal to it, keeps them as `uncommitted changes`); with no entry for this tree (no --lane, or --lane with no entry for this path) merged is enough, as on master. --apply, --branches and list mode keep today's rule (merged is enough). (A1) CHECKS and CLOSE_CHECKS are built from two shared tuples, keeping today's order. (A2) `branch_warns_only` lives on RunState, set in remove_path, and is no parameter of remove_one, delete_branch_after_removal or branch_stays.
- **Reasoning:** A lane branch with no commit of its own counts as merged, so a close deleted the only copy of its uncommitted plan. Ruled by agent-evals-74, 2026-11-29. Session-ruled, not user-ruled. Amendment, same session and date: the first ruling kept the files of an entry-less merged close, but two tests that ship on origin/master pin that such a close deletes them, so that part was withdrawn.
- **Alternatives rejected:** keeping the files on any close with no entry (conflicts with the shipped tests).
- **Trade-off accepted:** an entry-less zero-commit lane still loses its untracked plan files, as on master; a lane entry with no base commit keeps its files and needs a hand removal. Amendment (session ruling, agent-evals-74, 2026-11-29): plan files go for a merged lane with an entry whose tip differs from the base and whose branch reflog holds a commit of its own that the tip still contains (a reflog subject for a commit, cherry-pick, revert, `am` or clean merge, whose hash is an ancestor of the tip or is older than a finished rebase); a lane that only fast-forwarded or reset its commit away, or whose reflog is absent or unreadable, keeps them. With no entry for this tree, merged is enough.

### 29. Red list on d3355f7c6
- **Choice:** the two Agent-run red lists (Phase 2 and Phase 4) are recorded here. Run on 2026-11-29: the tests of 0dc5b55e9 on the scripts of d3355f7c6, with the new library files added so that the test setup could copy them.
- **Phase 2:** every test of spec Phase 2 not marked G fails: from_a_branch_behind_its_upstream, branch_ahead_and_behind, gone_upstream, failed_upstream_fetch, linked_worktree_caller, without_origin_head_a_non_lane_run, base_lacking_default_branch_commits, failed_default_branch_fetch, failed_fetch_with_no_last_known_ref, base_without_origin_head, unresolvable_base. The G tests pass.
- **Phase 4:** all 16 tests of CloseRemovalTest at 0dc5b55e9 fail; none is a guard. Rerun the same day with the tests of 8f4f0a514: the five tests added after it (a_lane_merged_only_into_a_local_integration_branch, a_detached_lane, a_lane_with_a_submodule, a_lane_with_an_ignored_nested_repository, a_lane_with_an_untracked_nested_repository) fail too, so all 21 fail.
- **Reasoning:** Recorded by agent-evals-74, 2026-11-29.
- **Alternatives rejected:** none.
- **Trade-off accepted:** none.

## Direction & Constraints

- All four items reproduce on d3355f7c6 (reproduction.md), so all four are built.
- The close removes only the worktree of the named lane. Any unknown keeps the tree.
- Never `--force`, `branch -D` or `fetch --prune` in product code.
- No test uses the real herdr server, lane file or origin. No live herdr-worktree, herdr-lane-resume or prune run.
- No full suite on this machine (ruling of 2026-11-28, carried in the lane brief): only the touched test files and lint.
- CLAUDE.md files, settings.json and orchestration.md are not edited; proposed lines go in the report.
- Two existing blind spots are not in scope: ignored files go with the tree, and skip-worktree edits do not show in status.

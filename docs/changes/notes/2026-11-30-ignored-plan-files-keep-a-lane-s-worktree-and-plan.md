---
type: "Change"
change_type: "fixed"
title: "Ignored plan files keep a lane's worktree and plan folders resolve in a repo that ignores docs/plans"
description: "A worktree holding git-ignored plan files is kept on close or prune as untracked ones are, and --home prints the docs/plans path when git ignores it."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-11-30T16:03:11-06:00"}
seq: 6
kind: "fix"
components: ["script/herdr-worktree-prune", "script/resolve-task-dir"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_herdr_worktree_prune.py::RemoveVerbTest::test_a_pushed_unmerged_lane_keeps_its_ignored_plan_file_on_close"
---

## Change

Plan folders are now git-ignored, so `git status` hid them from `herdr-worktree-prune` and a close deleted the only copy. The prune check now lists every untracked and ignored file under `docs/plans/` once. A file in the lane's own plan folder (`docs/plans/<last segment of the branch>/`) goes only when the leftover rule holds, and a close names it on the "deleted plan files:" line. A file under any other folder of `docs/plans/`, or a nested repository there, keeps the tree whether or not the branch is merged, and the keep reason names the first few of those files. `resolve-task-dir.sh --home` prints `<top>/docs/plans/<slug>` when git ignores that path.

## Evidence

Tests:

- `tests/scripts/test_herdr_worktree_prune.py` (close by subprocess, ignored plan file)

## Result

A pushed, unmerged lane keeps its ignored plan file on close.

## Watch

-

## Back-out

Revert the change; ignored plan files are removed with the worktree.

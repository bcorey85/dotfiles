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
test: "tests/scripts/test_herdr_worktree_prune.py::RemoveVerbTest::test_a_lane_with_no_commit_of_its_own_keeps_its_ignored_plan_file_on_close"
---

## Change

Plan folders are now git-ignored, so `git status` hid them from `herdr-worktree-prune` and a close deleted the only copy. The prune check now counts ignored files under the plan folder like untracked ones: they go only when the leftover rule holds. `resolve-task-dir.sh --home` prints `<top>/docs/plans/<slug>` when git ignores that path.

## Evidence

Tests:

- `tests/scripts/test_herdr_worktree_prune.py` (close by subprocess, ignored plan file)

## Result

A lane with no commit of its own keeps its ignored plan file on close.

## Watch

-

## Back-out

Revert the change; ignored plan files are removed with the worktree.

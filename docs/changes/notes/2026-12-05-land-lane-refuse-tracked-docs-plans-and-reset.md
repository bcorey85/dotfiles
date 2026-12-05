---
type: "Change"
change_type: "fixed"
title: "land_lane: refuse tracked docs/plans and reset refused master merge"
description: "land_lane.py refuses branches tracking docs/plans files and resets a newly created master merge commit when a pre-push check refuses."
generated: {"by": "antigravity/gemini", "at": "2026-12-05T00:00:00-06:00"}
seq: 1
kind: "fix"
components: ["script/land-lane", "script/merge-gate"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_merge_gate.py::MergeGateTest::test_refused_gate_resets_lane_head_to_pre_run_head_after_merging_master"
queue: ["land-lane-stops-on-a-branch-that-adds-files-under", "merge-gate-leaves-an-unpushed-master-merge-in-the"]
---

## Change

- `claude/.claude/scripts/tools/land_lane.py`:
  - Added `stop_on_tracked_plan_files(lane)` right after `merge_if_behind` to stop before push when the lane tracks any file under `docs/plans/`, printing the exact `git rm -r --cached docs/plans` command to untrack it.
  - Captured `pre_merge_head` before `merge_if_behind` and wrapped `stop_on_tracked_plan_files` and `check_pass` in a `try/except` that resets the lane back to `pre_merge_head` whenever a newly created master merge commit fails a pre-push check.

## Evidence

Old branches still tracking `docs/plans/` could re-publish plan files through `land_lane.py`, and refused `merge_gate.py` runs left an unpushed `origin/master` merge commit in the lane worktree, causing the next push to fail for unreviewed master files.

## Result

`land_lane.py` refuses tracked `docs/plans/` files before pushing, and refused `merge_gate.py` runs leave the lane worktree HEAD at its pre-run commit.

## Watch

-

## Back-out

Revert the `land_lane.py` commit.

---
type: "Change"
change_type: "fixed"
title: "The review loop puts nothing back after a merge moved HEAD mid-run"
description: "A fix-round put-back stops and touches nothing when HEAD took in a merge, or left the run's start commit, during the run, so it no longer reverts what the merge brought."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-09T07:16:25-06:00"}
seq: 1
kind: "fix"
components: ["script/review-core"]
evidence: ["incident"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest.test_base_merged_during_run_is_not_put_back"
queue: "355"
---

## Change

`claude/.claude/scripts/review/review_core.py` `start` saves `start_head`. `claude/.claude/scripts/review/stray_guard.py` `guard_pass` first checks HEAD: when a merge joined it since `start_head`, or it no longer descends from it, the pass stops as `head_moved` and puts nothing back. A plain commit made during the run keeps the guard on.

## Evidence

incident

## Result

Lane fix/fix-churn-subjects, 2026-12-09: merge_gate merged origin/master into the lane (f22681b41) one second after a branch-exit review run started there. The run's stray put-back then wrote the start tree back over 29 files the merge changed and restored 2 it deleted, so `git status` showed 32 entries. Throwaway repro (base merged mid-run, then a fix pass and verify): 3 status entries beside the fix edit before the change, 0 after. The new test fails on master and passes with the change.

## Watch

-

## Back-out

Revert the commit.

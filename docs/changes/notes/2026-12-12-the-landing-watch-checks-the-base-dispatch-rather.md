---
type: "Change"
change_type: "fixed"
title: "The landing watch checks the base dispatch rather than an earlier lane run"
description: "The post-merge CI watch limits its query to workflow dispatches on the base branch from dispatch time onward, and follows the same run on retry."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T10:17:37-06:00"}
seq: 1
kind: "fix"
components: ["script/merge-gate"]
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_merge_gate.py::MergeGateTest.test_a_green_run_for_the_merged_sha_lands_after_master_moved_during_the_wait"
queue: "422"
---

## Change

`claude/.claude/scripts/tools/merge_gate_revert.py` passes branch, event and creation-time filters to `claude/.claude/scripts/lib/github_run.py` for the landed SHA. Only a failed run followed by a failed later attempt of that same run can trigger a revert. Other completed outcomes such as cancellation are inconclusive. The pre-merge lookup keeps its original filters.

## Evidence

reproduction

## Result

PR #69 CI exposed two pre-watch assumptions in the merge-gate tests. The third query used only the workflow and SHA. On 96e83283d the old query returned the lane push, the scoped query returned no runs. The moving-base check now verifies the extra query targets the merged SHA and base dispatch. The GitHub stub fires its branch-move hook once across dispatches. Local suite: 6,431 tests, zero failures.

## Watch

Check the post-merge verdict against the base workflow run on the next landing.

## Back-out

Revert this commit before reverting the watch.

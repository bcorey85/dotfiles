---
type: "Change"
change_type: "fixed"
title: "The review base fold takes the merged-in side of notes-path conflicts"
description: "A review launch accepts the push gate's base when a merged-in parent conflicts with it only in notes paths."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-11-30T05:41:08-06:00"}
seq: 1
kind: "fix"
components: ["shared/merge-free-base", "script/code-review-start", "script/phase-start"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_review_launch.py::ReviewLaunchTest::test_the_push_gates_base_is_launchable_after_a_fix_and_a_master_merge_with_a_resolved_page_conflict"
---

## Change

The fold of a merged-in parent into the review base (`merge_free_base`) now takes the parent's side of each conflicted path when every conflicted path is a notes path. Before, any conflict stopped the launch. A conflict in any other path still stops it. Each fold commit keeps the merged-in parent as a git parent, so a second merge of the same branch is folded against the first. phase_start's `ticked_since` also subtracts the phases done at `kept_head`, since a folded plan can now lack a tick the branch made before `kept_head`.

## Evidence

A replay of seven merge shapes: the shapes where a generated page conflicted failed on master and on weekend-toolkit-fixes-v3; with the change all seven launch on the gate's base.

## Result

A review launch accepts the base the push gate names after a master merge whose only fold conflicts are in notes paths. A fold conflict in a code file still refuses. On a notes page on which a merged-in parent conflicts with the base folded so far, the base holds only that parent's side of the page, so the review diff can also show page changes the base already held: the branch's own from before the base, or those of an earlier parent that the later parent does not hold.

## Watch

-

## Back-out

Revert the change to merge_free_base.py, code_review_start.py and phase_start.py, and remove the test named in `test:` from tests/scripts/test_review_launch.py.

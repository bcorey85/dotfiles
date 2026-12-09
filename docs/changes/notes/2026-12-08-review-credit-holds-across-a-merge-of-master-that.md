---
type: "Change"
change_type: "fixed"
title: "Review credit holds across a merge of master that touches the branch's files"
description: "check_credit peels trailing merges that add no code beyond the base, so a credit stays valid after a merge of master, including the merge that merge_gate leaves behind when its suite fails."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T15:30:54-06:00"}
seq: 10
kind: "fix"
components: ["script/review-credit", "script/merge-gate"]
evidence: ["incident"]
watches: []
test: ""
queue: "319"
---

## Change

`claude/.claude/scripts/lib/review_credit.py` `check_credit`: when no row matches HEAD, it peels each trailing first-parent commit, merge or not, that adds no code over its first parent with the merged base commit (`peeled_heads`), and matches the rows against each peeled commit, newest first. A merge of master that touched the branch's files changed the diff's index lines, so the credit read as changed. merge_gate keeps its own merge after a failed suite, so every retry was refused on verify-branch. The commits that stop counting: base commits that a merge brought in. An evil merge, or a hand code resolution, is not peeled and still voids the credit.

## Evidence

incident

## Result

A manual walk: a credited lane, plus a clean merge of master that edits the lane's file, reads `matched` (it read `changed` before the change). A test showed a credit recorded at an earlier merge of master holding after a second merge; it was cut on the orchestrator's test-cap ruling. The same merge followed by a docs-only commit reads `matched`. The same merge amended with a code edit reads `changed`. The existing evil-merge tests in test_merge_gate.py pass.

## Watch

-

## Back-out

Revert the commit.

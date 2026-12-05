---
type: "Change"
change_type: "fixed"
title: "verify-log review credits the tree when it refuses an already-counted review"
description: "After a clean merge of a moved master, verify-log review still refuses with exit 2 but now records push credit for the current HEAD, so the push gate no longer denies the push."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-04T19:01:29-06:00"}
seq: 9
kind: "fix"
components: ["script/verify-log"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_verify_branch_script.py::ReviewLogTest::test_the_push_gate_credits_the_head_after_a_clean_merge_of_a_moved_master_though_the_log_is_refused"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`review/verify-log` `log_review` refused a second review for a tree a branch-review row already covers and returned before crediting anything. After a clean merge of a moved master, HEAD is a new tree the earlier credit does not cover, so the push gate denied the push. The refusal path now calls the shared `credit_reviewed_tree` helper (also used after a successful log), which records push credit for the current tree, the one a branch review covers. It still logs no rows and exits 2, and its message says the push check now credits the tree. The Owners list in `claude/.claude/scripts/CLAUDE.md` names the refusal path as a writer of the record.

## Evidence

A test in `tests/scripts/test_verify_branch_script.py` reviews a branch, moves master, merges it cleanly, runs verify-prep, then confirms `verify-log review` exits 2 and `push_review_state` reads reviewed.

## Result

The new test covers the merge case.

## Watch

None.

## Back-out

Revert the `verify-log` and test change.

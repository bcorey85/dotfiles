---
type: "Change"
change_type: "changed"
title: "merge_gate reads review credit directly"
description: "The verify-branch check reads lib/review_credit.check_credit instead of verify_common and reviewed_tree branch credit."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T22:00:00-06:00"}
seq: 47
kind: "user-rule"
components: ["script/merge-gate"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_merge_gate.py"
asked: "2026-12-06: collapse the verify stack onto review_credit (verify-stack-1206)"
proof: []
unmeasured: "The shrink of the protected set was checked by test_merge_gate_paths.py only."
---

## Change

`tools/merge_gate.py` reads `lib/review_credit.py` `check_credit` with open asks counted, in place of `review/verify_common.py` and `reviewed_tree.branch_review_credit`. Any status other than matched fails `verify-branch` with the same text as before. The gate no longer imports `review/verify_common.py`, so the protected set of files the gate trusts loses 16 files (79 to 63). G6 in docs/plans/verify-stack-1206/03-decisions.md records that a protected-set change computed from imports needs no user step.

## Evidence

user request: collapse the verify stack onto review credit (verify-stack-1206).

## Result

`test_merge_gate.py`, `test_merge_gate_revert.py`, `test_merge_gate_paths.py` and `test_review_credit.py` pass. Two verdicts changed (no ruling recorded yet): a clean merge of the base left on the lane now keeps the credit (test renamed `test_a_clean_merge_of_the_base_left_on_the_lane_keeps_the_credit`), and a lane ref named like the base now fails closed (the tests plant the ref, then credit with the true merge base).

## Watch

-

## Back-out

Revert this commit; the gate reads the verify context again.

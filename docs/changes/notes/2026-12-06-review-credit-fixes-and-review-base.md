---
type: "Change"
change_type: "fixed"
title: "review_credit fixes and review_base"
description: "Review credit keeps a narrow review's row after git prunes its folded base, and the open-asks field is gone."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T22:25:28-06:00"}
seq: 37
kind: "fix"
components: ["script/review-credit"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_review_credit.py::ReviewCreditCli.test_a_narrow_credit_matches_after_its_folded_commit_is_pruned"
---

## Change

review_credit stores a narrow review's merge-base sha as the row's base ref, so the row still resolves after git prunes the folded base. A row whose stored merge base is not on HEAD's history is skipped, and a work-tree check passes a null target through to the ancestor test. New review_base(repo) returns merge-base(default base ref, HEAD), and credit_rows(top) reads the stored rows. The open-asks count is deleted: the record and check flags, the row field, the check_credit parameter and its status. The credit store path no longer reads an environment override. review_driver's state-file reader is renamed state_base_commit so the name review_base has one owner.

## Evidence

census

## Result

A narrow credit still matches after its folded commit is pruned, and a row whose merge base is off HEAD's history reports changed.

## Watch

-

## Back-out

Revert the change to lib/review_credit.py and lib/reviewed_tree.py.

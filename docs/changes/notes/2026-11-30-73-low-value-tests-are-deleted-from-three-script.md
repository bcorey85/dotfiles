---
type: "Change"
change_type: "removed"
title: "73 low-value tests are deleted from three script test files"
description: "73 tests the user approved for deletion are gone from the test files of review-fix, the git discipline gate and the verify-branch scripts."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-30T09:36:43-06:00"}
seq: 3
kind: "user-rule"
components: ["script/review-fix", "script/git-discipline-gate", "script/verify-prep", "script/verify-log"]
evidence: ["user rule", "tests"]
watches: []
test: ""
asked: "2026-11-30: the user read a list of tests and approved deleting 73 of them"
unmeasured: "No mutation check was run on these 73 tests, so what each one alone would have caught is not known."
---

## Change

73 approved tests are deleted: 49 in `test_review_fix_script.py`, 9 in `test_git_discipline_gate.py` and 15 in `test_verify_branch_script.py`. The constant `PUSH_DENIED_PLAIN` went with its last user. No other test and no product code changed.

## Evidence

The user approved the list on 2026-11-30. Each file was run alone before and after. No mutation check was run on these 73.

## Result

| File | Tests before | Tests after | Seconds before | Seconds after |
| --- | --- | --- | --- | --- |
| `test_review_fix_script.py` | 424 | 375 | 410.9 | 362.8 |
| `test_git_discipline_gate.py` | 279 | 270 | 166.2 | 149.4 |
| `test_verify_branch_script.py` | 192 | 177 | 88.7 | 84.2 |
| All three | 895 | 822 | 665.8 | 596.4 |

Every remaining test passed in both runs. Each time is one run on a machine that other sessions were using.

## Watch

-

## Back-out

Revert the commit.

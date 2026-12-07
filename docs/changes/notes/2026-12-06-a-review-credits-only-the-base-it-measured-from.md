---
type: "Change"
change_type: "fixed"
title: "a review credits only the base it measured from, and push checks share one decision"
description: "Branch review credit records the review's real base (the default ref for a whole-branch review), the gate and push_branch.py share one push decision, head_run_reason follows github_run's rule, and refusals name push_branch.py."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T20:19:29-06:00"}
seq: 36
kind: "fix"
components: ["script/review-credit", "script/reviewed-tree", "script/push-branch", "script/git-discipline-gate", "script/review-driver", "script/ci-run"]
evidence: ["test"]
watches: []
asked: "2026-12-06 close-branch review of #99: a review measured from HEAD gave merge_gate branch credit for unreviewed commits; the gate and push_branch.py disagreed on push credit."
---

## Change

- review_credit.write_credit (through whole_branch_base_ref) stores the default base ref for a review that started at or before the branch's merge base, and the review's own base otherwise, so a narrow review gives merge_gate no branch credit and a clean merge of master keeps whole-branch credit.
- reviewed_tree.push_credit_state is the one push decision for the gate and push_branch.py.
- ci_run.head_run_reason counts only push and workflow_dispatch runs on HEAD and judges the newest.
- The round-cap refusal and, under the suites-on-GitHub setting, the gate's push denial name push_branch.py.
- suites_on_github.push_branch_command owns that printed command.
- With no change in scope, review_driver says whether its default base is the last reviewed base or the upstream merge base.
- A credit row whose stored merge base is not in HEAD's history is skipped when no base is given.
- A narrow base folded with a later master merge has several merge bases with HEAD; every one must predate the branch start for whole-branch credit.

## Evidence

test_review_driver: test_a_review_measured_from_head_gives_the_merge_gate_no_branch_credit.

## Result

A HEAD-based review no longer lets unreviewed commits through merge_gate verify-branch.

## Watch

-

## Back-out

Revert the commit.

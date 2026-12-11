---
type: "Change"
change_type: "fixed"
title: "push_branch refuses a branch that changes code with no review record"
description: "push_branch refuses a branch with no review credit row when it changes code against its base; a branch that changes none, and the default branch of a direct-edit repo, still push."
generated: {"by": "claude-code/claude-fable-5-2", "at": "2026-12-07T11:31:34-06:00"}
seq: 12
kind: "fix"
components: ["script/push-branch", "script/review-credit"]
evidence: ["incident"]
watches: []
test: "tests/scripts/test_push_branch.py::PushBranchCli.test_a_branch_that_changes_code_with_no_review_record_is_refused"
queue: "222"
---

## Change

A repo folder with no credit row used to push with reason `no-review-record`. push_branch now asks review_credit `changes_code`: a code change against the merge base with the default base ref (or `--base`) is refused and the reason names /review; no code change pushes as `no-code-change`; an unreadable base is refused and names `--base`. The default branch of a direct-edit repo pushes as `default-branch`, before the credit check, so old credit rows in that checkout no longer refuse it. In a folder that has credit rows, a branch that matches none and changes no code also pushes as `no-code-change`. The scripts/CLAUDE.md owner lines name `changes_code`, `counted_event_runs` and the new `head_run_reason` rule.

## Evidence

incident: one work run, a commit merged into a sprint branch in a folder with no credit row pushed unreviewed (#222).

## Result

Replay on a scratch repo: the code branch is refused and the remote holds no such branch; the docs-only branch pushes. The same replay on master pushed both.

## Watch

-

## Back-out

Revert this commit.

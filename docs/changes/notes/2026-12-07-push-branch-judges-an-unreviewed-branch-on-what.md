---
type: "Change"
change_type: "fixed"
title: "push_branch judges an unreviewed branch on what its push adds"
description: "push_branch judges a branch with no review record on the code its push adds over its remote-tracking branch, and against the base only when the branch has none."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T13:16:16-06:00"}
seq: 16
kind: "fix"
components: ["script/push-branch", "script/review-credit"]
evidence: ["incident"]
watches: []
test: "tests/scripts/test_push_branch.py::PushBranchCli.test_an_unreviewed_branch_is_judged_on_what_the_push_adds_over_its_upstream"
queue: "232"
---

## Change

The no-record decision moves from push_branch into `review_credit.unreviewed_push`. A branch with a `<remote>/<branch>` tracking ref is judged on the code the push adds over that ref; a branch with none is judged against `--base` or the default base ref, as before. The default branch with no `--base` still pushes. `pushes_default_branch` moves to review_credit with it.

## Evidence

incident: a long-lived branch with one notes commit over its remote copy was refused because its whole diff against master changes code, all of it already pushed (#232).

## Result

Replay on a copy of the long-lived branch: a docs/ commit over its remote copy is allowed as `no-code-change`; a new branch with code and no tracking ref is refused. The real waiting commit edits a root Markdown file that the repo's notes list does not name, so it still counts as code and stays refused.

## Watch

-

## Back-out

Revert this commit.

---
type: "Change"
change_type: "fixed"
title: "push_branch and rule 8 leave master's commits out of what a push adds"
description: "A branch with no review record is judged on the code its push adds over its remote branch with the base's commits merged in, so a merge of master no longer counts master's landed code as unreviewed."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T15:30:53-06:00"}
seq: 9
kind: "fix"
components: ["script/push-branch", "script/review-credit"]
evidence: ["incident"]
watches: []
test: "tests/scripts/test_push_branch.py::PushBranchCli.test_an_unreviewed_branch_that_merges_master_does_not_count_masters_code"
queue: "317"
---

## Change

`claude/.claude/scripts/lib/review_credit.py` `unreviewed_push` diffed a tracked branch against `<remote>/<branch>` alone and ignored `--base`. It now diffs against the `git merge-tree` of `<remote>/<branch>` and the newest base commit that HEAD holds (`adds_own_code`). The commits that stop counting: commits reachable from the base ref (`--base`, else the default base ref) that a merge brought into the branch. The branch's own commits, a merge's hand conflict resolution in a code path, and a merge of any other branch still count. `push_branch.py` and `git_discipline_gate.py` rule 8 share the function.

## Evidence

incident

## Result

The new test fails on master with the refusal seen on 2026-12-08, and passes with the change.

## Watch

-

## Back-out

Revert the commit.

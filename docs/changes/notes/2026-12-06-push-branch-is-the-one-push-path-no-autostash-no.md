---
type: "Change"
change_type: "fixed"
title: "push_branch is the one push path: no autostash, no notes-only pass, credit from check_credit"
description: "push_branch integrates without a stash, drops the notes-only pass, pushes master in a direct-edit repo and reads review_credit.check_credit."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T22:39:26-06:00"}
seq: 39
kind: "fix"
components: ["script/push-branch", "script/git-discipline-gate"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_push_branch.py::PushBranchCli.test_a_tracked_edit_with_a_moved_remote_stops_and_leaves_no_stash"
---

## Change

- `scripts/tools/push_branch.py`: the integrate step is `git rebase --rebase-merges --no-autostash` onto the ref the preflight fetched (no second fetch); a tree with tracked edits and a moved remote stops with "commit your work, then rerun".
- The notes-only push exemption is deleted.
- A direct-edit repo pushes master; the `worktree-` refusal stays.
- Credit comes from `review_credit.check_credit`.
- `is_direct_edit_repo` moves from the gate to `scripts/lib/direct_edit_repo.py`.

## Evidence

tests

## Result

push_branch is the one push path: no stash, no notes-only pass, and a push of code changed since the credited review is refused.

## Watch

-

## Back-out

Revert this commit; the autostash pull, notes-only pass and the gate-local direct-edit reader return.

---
type: "Change"
change_type: "fixed"
title: "A merged lane closes over its ignored plan folder named for a ticket"
description: "herdr-lane-resume --close and herdr-worktree-prune remove a merged lane whose only leftover is an ignored plan folder named for a ticket, not the branch."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T21:32:57-06:00"}
seq: 37
kind: "fix"
components: ["script/herdr-worktree-prune"]
evidence: ["transcript read"]
watches: []
test: ""
---

## Change

- `scripts/.local/lib/worktree_plan_files.py`: the lane's own plan folder is the folder named for the branch's last segment, as before; else, when the untracked plan files all sit in one folder and none changed after the tip commit, that folder. `check_plan_files` and `delete_plan_files` both read it through `own_plan_folder`.
- A plan folder written after the tip commit, or a second folder, still keeps the tree.

## Evidence

- agent-evals #163: 2 of 2 lane closes on 2026-12-06 refused with "plan files stay: docs/plans/AE-99/00-ticket.md" on a merged branch named collapse/review-credit-finish, and each needed a manual worktree remove and workspace close.
- `herdr-worktree-prune --check` on that worktree now reads `remove`.

## Result

Unmeasured beyond the check above on the one real worktree. No new test: the fix unblocks a close, and the existing test that keeps a plan folder written after the merge still pins the safe side.

## Watch

None.

## Back-out

Revert the commit.

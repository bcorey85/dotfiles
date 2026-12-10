---
type: "Change"
change_type: "fixed"
title: "Herdr worktree launch uses the shared branch push policy"
description: "Herdr worktree launch uses the normal branch-push command and shows its review reminder instead of pushing through a separate path."
generated: {"by": "process:pi", "at": "2026-12-10T07:57:16-06:00"}
seq: 4
kind: "fix"
components: ["script/herdr-worktree"]
evidence: ["session"]
watches: []
test: ""
queue: "417"
---

## Change

`scripts/.local/bin/herdr-worktree` uses `push_branch.py --no-pull` for the initial push so an already open pane cannot have its checkout changed by an integrate step. Review reminders are printed; a push failure still leaves the lane running and names the same no-pull retry command, pinned to the branch the launcher created.

## Evidence

session

## Result

All 110 Herdr worktree and push tests pass, including failed pushes and quoting the retry target. A launcher failure no longer recommends a raw Git push.

## Watch

-

## Back-out

Revert the commit.

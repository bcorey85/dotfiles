---
type: "Change"
change_type: "fixed"
title: "push_branch merges the remote branch when the local branch holds merge commits"
description: "push_branch merges the moved remote branch when the local branch holds merge commits, instead of rebase --rebase-merges, which replayed conflicts the merges had resolved."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T15:30:55-06:00"}
seq: 11
kind: "fix"
components: ["script/push-branch"]
evidence: ["incident"]
watches: []
test: ""
queue: "316"
---

## Change

`claude/.claude/scripts/tools/push_branch.py` `_integrate_remote_branch` runs `git merge --no-edit <remote>/<branch>` when `<remote>/<branch>..HEAD` holds a merge commit, else `git rebase --no-autostash`.

## Evidence

incident

## Result

A manual walk: a branch that holds a merge of master, with a peer commit on its remote branch, merges and pushes.

## Watch

-

## Back-out

Revert the commit.

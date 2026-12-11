---
type: "Change"
change_type: "changed"
title: "push_branch lets the first push of a CI-only branch go"
description: "push_branch lets a branch with no remote branch yet push once when the newest full check of its tree deferred to CI, so a lane in a CI-only repo can start the run its review credit waits on."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T15:30:56-06:00"}
seq: 13
kind: "user-rule"
components: ["script/push-branch"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-12-08: the user chose to let only the first push of a branch go when its newest full-check receipt defers to CI, with every later push, PR and land still needing the credit"
proof: []
queue: "318"
---

## Change

`claude/.claude/scripts/tools/push_branch.py` `judge_push`: when the credit refuses, the branch has no `<remote>/<branch>` ref, and the newest full-check receipt valid for the tree is `not run (CI)`, the push goes with the reason `first-push-for-ci`.

## Evidence

user rule

## Result

A manual walk: refused with no receipt, pushed once with a CI receipt, refused on the second push.

## Watch

-

## Back-out

Revert the commit.

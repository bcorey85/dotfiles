---
type: "Change"
change_type: "fixed"
title: "Close-branch passes the requested base to branch-prep"
description: "Close-branch forwards base=<ref> when it prepares the branch audit."
generated: {"by": "pi/assistant", "at": "2026-12-09T18:42:22-06:00"}
seq: 6
kind: "fix"
components: ["skill/close-branch"]
evidence: ["command replay"]
watches: []
test: ""
---

## Change

In `claude/.claude/skills/close-branch/SKILL.md`, Step 1 passes the caller's base to `refactor_flow.py branch-prep`. With no base argument, discovery is unchanged.

## Evidence

The queue report described a six-file change sent to the reviewer as 154 files because the skill dropped the base.

## Result

With head `ca201e73c`, branch-prep reported five files against `master`, but only the four changed by that commit against its requested parent `ca201e73c^`. With no override on the fix branch, branch-prep reported `origin/master` from upstream.

## Watch

None.

## Back-out

Revert the Step 1 edit.

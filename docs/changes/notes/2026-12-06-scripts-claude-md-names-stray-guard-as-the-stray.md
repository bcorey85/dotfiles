---
type: "Change"
change_type: "changed"
title: "scripts CLAUDE.md names stray_guard as the stray-file gate owner"
description: "The scripts owner list names review/stray_guard.py for the stray-file gate and the saved tree diff."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T21:42:28-06:00"}
seq: 38
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: ""
---

## Change

`claude/.claude/scripts/CLAUDE.md` names `review/stray_guard.py` as the owner of the stray-file gate, `core_git`,
`run_check_cmd` and the tree diff saved beside the state, and drops the stray-file guard from `review_core.py`'s entry.

## Evidence

None: an owner line for a module split out of review_core.py.

## Result

Not measured.

## Watch

None.

## Back-out

Revert the commit.

---
type: "Change"
change_type: "added"
title: "review_core gives round-two reviewers the round-one fix diff"
description: "verify writes the fix pass's diff against the reviewed tree; the round-two review action names it and the driver adds live's fix-diff line."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T09:51:02-06:00"}
seq: 11
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: ""
---

## Change

`record` saves the reviewed work tree; `verify` writes `<state>.round<N>-fix.diff`; `context_block` adds `FIX_DIFF_LINE`.

## Evidence

None: a port of live /review's round-two brief.

## Result

Not measured.

## Watch

None.

## Back-out

Drop `fix_diff_path` and the `FIX_DIFF_LINE` part.

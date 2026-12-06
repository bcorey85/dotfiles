---
type: "Change"
change_type: "fixed"
title: "review_core stops when a fix pass guts the change"
description: "A fix pass that removes half or more of the change's added lines stops the loop with fix_gutted_change, through live change_removal.is_gutted."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T09:51:04-06:00"}
seq: 13
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: ""
---

## Change

`start` saves the change at HEAD; `verify` measures removal with live `ChangeUnderReview.removal`, `is_gutted` and
`removal_blocker`.

## Evidence

None: a port of live check_pass_result.

## Result

Not measured.

## Watch

None.

## Back-out

Drop `gutted_blocker` from `cmd_verify`.

---
type: "Change"
change_type: "fixed"
title: "Round-cap credit reads the suite run on the moved tree after a setting skip"
description: "round_cap_coverage reads the suite run on the tree as it stands when the newest full-check receipt is the setting's skip, whether or not the tree moved; other refusals name the receipt problem."
generated: {"by": "claude-code/claude-fable-5-2", "at": "2026-12-07T11:31:35-06:00"}
seq: 14
kind: "fix"
components: ["script/round-cap-coverage"]
evidence: ["incident"]
watches: []
test: ""
queue: "226"
---

## Change

A setting-skipped receipt checked no tree, so round_cap_coverage no longer needs it to match the tree: it goes to the local suite receipt or the green GitHub run on the tree. A refusal for an invalid receipt now carries the receipt's problem after the fixed text. The setting-skip refusal also names the local suite receipt, the way out where push_branch refuses the push.

## Evidence

incident: one lane, `review_driver --resume` after a committed fix pass recorded no credit until full_check.py was rerun by hand (#226).

## Result

Replay: a setting-skipped receipt, a committed fix on top, a green run on HEAD. This branch answers covered; master answers the bare refusal.

## Watch

-

## Back-out

Revert this commit.

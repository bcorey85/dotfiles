---
type: "Change"
change_type: "added"
title: "review_core applies the plan's standing reword ruling to asks"
description: "With a plan set, review_core records an ask that rewords an acceptance criterion as a fix when the plan's decision log holds a standing reword ruling, before any ruler sees it."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T09:40:02-06:00"}
seq: 5
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: ""
queue: "port-the-lens-split-defect-bar-and-a-fix-checks"
---

## Change

`cmd_record` in `scripts/review_core.py` reads `standing_rulings.reword_ruling` for the plan and turns each ask whose
title and detail pass `standing_rulings.impact_rewords_criterion` into a fix, with the ruling's label as its reason.
Live's owner-line standing rulings are not ported: review_core files no sign-off-line asks.

## Evidence

None: a port of live /review's behavior, for parity before a swap bench.

## Result

Not measured.

## Watch

None.

## Back-out

Remove the `apply_standing_ruling` call from `cmd_record`.

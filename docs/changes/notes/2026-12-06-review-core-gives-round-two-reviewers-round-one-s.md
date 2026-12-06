---
type: "Change"
change_type: "added"
title: "review_core gives round-two reviewers round one's findings"
description: "Round-two reviewers get round one's fixed and rejected findings as prior issues, rendered by live /review's review_scope_lines."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T09:40:04-06:00"}
seq: 7
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: ""
queue: "port-the-lens-split-defect-bar-and-a-fix-checks"
---

## Change

`cmd_verify` in `scripts/review_core.py` stores the round's fixed findings as `fixed` and rejected ones as `skipped`
with the ruling's reason, and the next review action carries them. `scripts/review_driver.py` renders them with
`review_loop_prompts.review_scope_lines`. Live's open-asks block is not ported: review_core never reviews while an ask
is open.

## Evidence

None: a port of live /review's behavior, for parity before a swap bench.

## Result

Not measured.

## Watch

None.

## Back-out

Drop `prior_issues` from the review action.

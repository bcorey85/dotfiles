---
type: "Change"
change_type: "fixed"
title: "review_driver hands an ask the ruler cannot settle to the user"
description: "Under --rule-asks the ruler may answer 'user'; that ask, and one it leaves unruled, stays open and the driver returns the ask action, where it used to record a reject."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T09:40:03-06:00"}
seq: 6
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: ""
queue: "port-the-lens-split-defect-bar-and-a-fix-checks"
---

## Change

`RULINGS_SCHEMA` in `scripts/review_driver.py` adds the decision `user`. `run_rule_asks_step` records only accept and
reject rulings, and `run_loop` returns when asks remain open, so the caller puts them to the user.

## Evidence

None: a port of live /review's behavior, for parity before a swap bench.

## Result

Not measured.

## Watch

None.

## Back-out

Record a reject for each unruled ask in `run_rule_asks_step`.

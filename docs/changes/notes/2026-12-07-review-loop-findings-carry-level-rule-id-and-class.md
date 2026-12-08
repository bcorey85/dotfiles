---
type: "Change"
change_type: "changed"
title: "Review loop findings carry level, rule_id and class"
description: "Reviewer findings now require the severity-core level, rule_id and class; the review loop writes its finding, run and metrics rows again, to the local files."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T19:56:37-06:00"}
seq: 32
kind: "user-rule"
components: ["script/review-core", "script/review-driver", "script/log-review-finding", "script/log-review-metrics"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_review_driver.py"
asked: "2026-12-07: finding rows log the severity-core level and rule id (agent-evals #267); user ruling the same day that agent-ledger is deprecated and rows go to the local file"
proof: []
unmeasured: "Pending until the branch ends: the real review run whose rows show level and rule_id, and an ask carrying a level."
---

## Change

Reviewer findings now require level, rule_id and class. A bad level or class is refused; a malformed rule_id is kept as null with one stderr line. severity-core's gate line and Consumer mapping name the level an ask carries.

## Evidence

user request: agent-evals #267, with the rulings in the plan folder's decision log.

## Result

Filled at branch end.

## Watch

-

## Back-out

Revert this branch's commits; findings go back to severity only and the loop writes no rows.

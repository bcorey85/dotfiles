---
type: "Change"
change_type: "fixed"
title: "review_driver hands every protected-file ask to the user"
description: "With --rule-asks, an ask on a protected file (CLAUDE.md, settings.json and the harness's other protected files) goes to the user and never to the headless ruler."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T15:14:02-06:00"}
seq: 22
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest::test_rule_asks_hands_a_protected_file_ask_to_the_user_and_never_to_the_ruler"
asked: ""
proof: []
unmeasured: "found by the dogfood /review of this branch; no intake metric counts protected-file asks."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`review_driver.run_rule_asks_step` adds each ask whose file `review_core.is_protected_file` names to the user's asks
before the ruler runs, so the loop pauses on it. `credit_refusal` reads a capped run through
`capped_review.effective_status` in place of its own receipt check.

## Evidence

None: the dogfood /review of feat/review-core found that the ruler could accept a fix to a file review_core turns
into an ask so the user decides.

## Result

Not measured.

## Watch

None.

## Back-out

Drop the protected-file loop from `run_rule_asks_step`.

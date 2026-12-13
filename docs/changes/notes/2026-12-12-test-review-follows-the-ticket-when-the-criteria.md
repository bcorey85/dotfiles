---
type: "Change"
change_type: "changed"
title: "Test review follows the ticket when the criteria file disagrees"
description: "The test reviewer asks for the assertion the ticket requires, even when the source and criteria file agree on another value."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T21:40:35-06:00"}
seq: 62
origin: "session-report"
kind: "structured"
asked: "2026-12-13: Publish the counts for the existing wording despite the single-fixture HOLD. This authorizes documentation only, not a reviewer change."
components: ["agent/test-reviewer"]
evidence: ["rule meter"]
watches: []
proof: ["2026-12-12-ticket-wording-wins-both-test-review-conflicts"]
unmeasured: "Neither replay tested a missing ticket or measured live defects."
impact: {"metric": "quality", "before": 16, "after": 0, "unit": "reports missing the ticket fix in 16 reviews", "better": "lower", "finding": "2026-12-12-ticket-wording-wins-both-test-review-conflicts"}
---

## Change

Step 3b of `agents/test-reviewer.md` puts the ticket's ACs ahead of the criteria file and plan. With no ticket, the criteria file outranks the plan. This records the result for the wording already shipped in 30dd77d81.

## Evidence

Agent-evals #22. Sonnet 5.5 reviewed the same passing assertion against conflicting documents with the former and current paragraphs. The meter required a fix naming the test and ticket value. An ask alone did not qualify.

## Result

Invoice: 0/8 former, 8/8 current. Subscription (held out): 0/8 former, 8/8 current. Both cleared the 33-point threshold. All 16 reports using the current wording cited the assertion conflict, not just the ticket wording in an unrelated finding.

## Watch

Recheck both cases with `rule_meter.py regress --rule ticket-outranks-criteria`. Inspect whether any miss kept the wrong value or asked which document to follow.

## Back-out

If a later version follows the criteria file against the ticket, restore the measured Step 3b from 3446007ee and repeat both checks.

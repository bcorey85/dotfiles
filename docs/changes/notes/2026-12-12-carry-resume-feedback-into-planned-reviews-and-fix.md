---
type: "Change"
change_type: "fixed"
title: "Carry resume feedback into planned reviews and fix passes"
description: "Reviewers and fix coders get the same phase notes and current loop rulings, even with a plan."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T14:47:37-06:00"}
seq: 41
kind: "procedure-rule"
components: ["agent/review-loop"]
evidence: ["reproduction"]
watches: []
asked: "2026-12-12: The user approved work on #16 to carry resume rulings into re-review."
proof: ["2026-12-12: Pi read-only prompt assembly, mission 51bc33bf-b2d3-451a-ac1c-ed15eadb8698. The planned test reviewer and accepted-ask coder both got Preserve case, the amber/blue exclusion and A7 rejected / A8 accepted. Fresh standalone review got only Inspect escaping."]
queue: "16"
---

## Change

`claude/.claude/skills/_shared/review-loop.md` builds one notes block for both dispatches. Read the current phase's run-notes.txt even with a plan, refresh on resume, and include the current loop's ruled asks with outcomes and reasons. A fresh loop starts without prior asks. Keep caller notes separate.

## Evidence

Issue #16: a review restored excluded words. The live reviewer template included caller notes only without a plan. The fix prompt included notes but did not list the other rejected asks.

## Result

The prompt assembly walkthrough carried the exclusion once in each prompt and kept the unrelated standalone handoff separate. This verifies transmission, not whether a model recognizes a conflicting proposal. Routing those proposals remains open on #16.

## Watch

Check the next planned resume for a repeated rejected request, especially when a different ask was accepted.

## Back-out

Revert the template and anchors. No stored format changed.

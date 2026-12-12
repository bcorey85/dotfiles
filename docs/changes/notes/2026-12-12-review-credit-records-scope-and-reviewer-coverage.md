---
type: "Change"
change_type: "fixed"
title: "Review credit records scope and reviewer coverage"
description: "Standalone review logs each reviewer even without a named lane. Credit records the scope and reviewer roles, including an explicit empty list."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T16:42:19-06:00"}
seq: 46
kind: "procedure-rule"
components: ["agent/review-loop"]
evidence: ["tests"]
watches: []
asked: "2026-12-12: the user selected #478 to restore review coverage without changing push policy"
proof: ["2026-12-12: a disposable Git replay ran full_check.py, log-review-finding, loop_credit.py record and push_branch.py --dry-run for standalone, test-only phase, no-reviewer phase and branch exit. Seven run rows matched seven synthetic direct dispatches in a scratch intake; six were priced and one remained unknown."]
queue: "478"
---

## Change

`claude/.claude/skills/_shared/review-loop.md` defaults the lane to `none`, identifies the scope in each reviewer prompt and logs one run per dispatch, including both code lenses. It passes the scope and distinct roles sent across rounds to `claude/.claude/scripts/review/loop_credit.py`. The CI retry carries them forward. An empty list means no reviewer ran; legacy credit without this field has unknown coverage.

## Evidence

tests

## Result

All four credit records matched the expected reviewer sets and each dry push remained reviewed. The CLI rejected four malformed combinations. The 56 full-check receipt tests passed. The replay used no models and does not measure work savings.

## Watch

Compare logged dispatches, marked transcripts and priced calls by week, scope and reviewer before interpreting a cost drop.

## Back-out

Revert the loop instructions and credit flags together. Existing credit remains readable.

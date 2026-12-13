---
type: "Change"
change_type: "fixed"
title: "Carry repository limits and branch test caps into review fixes"
description: "The live review loop supplies repository limits and ticket criteria even without a plan, recounts tests on retries and checks the cap after fixes."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T21:21:22-06:00"}
seq: 55
kind: "procedure-rule"
components: ["agent/review-loop"]
evidence: ["reproduction"]
watches: []
asked: "2026-12-12: The user approved batching #362 and #213 to stop review fixes from adding tests outside the allowed scope."
proof: ["2026-12-12 local Git walkthrough: resolve-task-dir.sh ABC-362 and the explicit task directory returned the same folder with 00-ticket.md and AC5 in acceptance-criteria.md, no plan. source_paths.py --base master returned [] initially and tests/scripts/test_import.py on retry. git status -uall and the test definition showed one untracked test, changing the AC5 count from 0/1 to 1/1."]
---

## Change

In `claude/.claude/skills/_shared/review-loop.md`, pass the existing repo rules and sourced cap in the shared dispatch notes. Read branch-exit criteria before review rather than waiting for the verifier. Recount on retries, cite the restriction on a skipped test and check the cap after the fix, even for a brief-only cap.

## Evidence

In #362 the fix coder added four tests despite a one-test limit. #213 reported extra tests and fixes for speculative cases. The coder already has a scope rule but the plan-free dispatch did not carry the criteria file or the narrower repository rules.

## Result

The plan-free walkthrough found both sources and an exhausted cap on retry. This checks input availability, not model adherence. No change to the headless driver or the general coder test policy.

## Watch

Check the next capped close pass for the source, count and any skipped findings.

## Back-out

Revert the shared review-loop handoff and its anchor updates.

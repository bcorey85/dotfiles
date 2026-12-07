---
type: "Change"
change_type: "changed"
title: "The criteria stage moves into review_driver and close-branch drops its reviewers and gate"
description: "review_driver --criteria runs plan-verifier after a clean review and logs its verdict rows through lib/verifier_rows.py; plan-verifier returns a JSON object; close-branch runs two reviewers, one coder and the driver."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T23:22:31-06:00"}
seq: 48
kind: "fix"
components: ["skill/close-branch", "agent/plan-verifier", "script/review-driver", "script/verifier-rows"]
evidence: ["census"]
watches: []
test: ""
---

## Change

- Added `lib/verifier_rows.py` (inputs, prompt, row rules, ledger rows, checklist, escape dedupe) and `lib/verifier_report.py` (markdown report parser). `verify_common.py` imports the helpers it shared.
- Added `review_driver.py --criteria`: after the loop ends done with no blocker, plan-verifier runs against the review base with a JSON schema, its rows are checked and logged, and credit is recorded after it. A label or id with no verdict becomes a `missing` gap; a `done` row for the plan's open close pass is deferred and never logged.
- `plan-verifier.md` returns one JSON object in place of a markdown report.
- `close-branch/SKILL.md` runs two report-only reviewers, one fix coder and the driver (Step 4), and the closing-phase text names the same flow.

## Evidence

census

## Result

Every wiring change moves a command or a report shape; no rule text changes in the reviewers.

## Watch

-

## Back-out

-

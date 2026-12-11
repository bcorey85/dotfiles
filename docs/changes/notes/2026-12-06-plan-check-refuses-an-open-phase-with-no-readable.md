---
type: "Change"
change_type: "fixed"
title: "plan_check refuses an open phase with no readable Automated Verification checks"
description: "plan_check now refuses any open non-closing phase with zero readable Automated Verification checks (including phases with no Automated Verification heading at all, such as `#### Verification:`), naming the phase and file line. Before, it read zero items and exited 0 silently."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-06T22:41:35-06:00"}
seq: 40
kind: "fix"
components: ["script/plan-check"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_plan_check.py::PlanCheckVerdictTest.test_an_open_phase_with_no_automated_verification_heading_fails_and_names_the_phase"
---

## Change

`code/plan_verification.py` `_phase_verification_problems` now returns a failure row naming the file line and phase whenever an open non-closing phase produces zero readable Automated Verification rows from `phase_verification_rows`. Closing phases (`Verify pass`, `Close pass`, `Refactor pass`) and closed/moved phases are unchanged.

## Evidence

Deferred finding on `fix/plan-check-heading-level` (2026-12-06, agent-evals #173): an open phase headed `#### Verification:` read zero checks and exited 0 silently.

## Result

`plan_check.py check` exits 1 and names the phase when an open non-closing phase has no readable Automated Verification checks. All 28 real plans on this machine have zero empty open phases.

## Watch

None: proved by test.

## Back-out

Remove the `if not entry["closing"] and not rows:` refusal in `code/plan_verification.py`.

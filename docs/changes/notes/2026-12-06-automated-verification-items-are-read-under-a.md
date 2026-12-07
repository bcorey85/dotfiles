---
type: "Change"
change_type: "fixed"
title: "Automated Verification items are read under a heading of any level"
description: "plan_check, criteria_dry_run and the gate readers now read Automated Verification items under the heading at any level (`##### Automated Verification:` included), and plan_check and criteria_dry_run refuse a misworded verification heading at any level with its file line and phase. Before, a level 5 heading gave zero items and both commands exited 0 with no output."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T21:30:17-06:00"}
seq: 37
kind: "fix"
components: ["script/plan-format", "script/plan-check", "script/criteria-dry-run"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_plan_check.py::PlanCheckVerdictTest::test_items_under_a_level_five_verification_heading_are_checked"
---

## Change

`lib/plan_sections.py` `verification_list_items` opens the list at an `Automated Verification` heading of levels 1 to
6. The list ends at a heading of level 4 or its own level, whichever is deeper, or any higher one, at the next Success Criteria, Automated or Manual
Verification heading, or at a `---` rule. With `strict`, a heading of any level that names automated verification in
other words raises, and the row names the phase. `criteria_dry_run.py` now reads strictly and exits 1 on that error.

## Evidence

An eng-spec run on 2026-12-06 wrote `##### Automated Verification:`. plan_check and criteria_dry_run read zero items
and exited 0 silently (agent-evals #171).

## Result

The same plan now gives the unrunnable-item row from plan_check (exit 1) and an UNPARSED check from criteria_dry_run
(exit 1).

## Watch

None: proved by test.

## Back-out

Restore the `#### `-only match in `verification_list_items` and the non-strict read in `criteria_dry_run.py`.

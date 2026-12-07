---
type: "Change"
change_type: "changed"
title: "review_driver builds the full-check command"
description: "review_driver.py --full-check builds the full_check.py command, so the review, fix and code skills no longer name full_check.py."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T22:21:55-06:00"}
seq: 40
kind: "fix"
components: ["script/review-driver", "skill/review", "skill/fix", "skill/code"]
evidence: ["tests/scripts/test_review_driver.py"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest::test_full_check_flag_saves_a_check_command_with_the_folded_base_plan_and_phase"
---

## Change

`review_driver.py` takes `--full-check` in place of a hand-written `--check` string, and `--ci-gate <run>` with it. The
driver builds the `full_check.py` command: the log beside the state file, `--base` with the folded base when the caller
gave one, `--plan` and `--phase` when both are set. The `/review`, `/fix` and `/code` skills pass `--full-check`; `/code`
passes `--ci-gate` as a driver flag. The scripts owner line names the driver as the builder of the argv.

## Evidence

Tests: tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest::test_full_check_flag_saves_a_check_command_with_the_folded_base_plan_and_phase.

## Result

The saved check command names `full_check.py`, the folded base, the plan and the phase.

## Watch

-

## Back-out

Revert the commit.

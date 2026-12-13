---
type: "Change"
change_type: "changed"
title: "Share phase tick detection across committed and ignored plans"
description: "Phase start uses one phase-status reader and one check for the first newly completed phase on resume."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T13:40:03-06:00"}
seq: 40
kind: "fix"
components: ["skill/code"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_phase_start.py::PhaseStartTest.test_resume_after_ticking_a_git_ignored_plan_starts_a_new_record_at_head"
asked: "2026-12-12: the user selected #455 to simplify phase_start.py"
queue: "455"
---

## Change

`claude/.claude/scripts/code/phase_start.py` reads completed phase numbers once per plan version. Committed plans compare against the merge-free base and the saved head. Ignored plans compare against the saved snapshot. Both use the same check for the first newly completed phase and report parse errors across the whole source before trusting it.

## Evidence

tests

## Result

The same 41 phase-start tests passed before and after. The script shrank from 432 to 403 lines without changing the CLI or saved record format.

## Watch

Check resume reports for a missed tick or an unexpected reset after a merge.

## Back-out

Revert this change.

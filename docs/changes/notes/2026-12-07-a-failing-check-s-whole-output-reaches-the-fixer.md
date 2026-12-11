---
type: "Change"
change_type: "fixed"
title: "A failing check's whole output reaches the fixer, and a stopped run keeps its verified fixes"
description: "verify saves the check's whole output beside the state and the fix_checks brief names it; a run that stops check_still_failing marks the round's fixes fixed when the tree changed."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T15:55:29-06:00"}
seq: 22
kind: "fix"
components: ["script/review-core", "script/review-driver"]
evidence: ["work incident"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest.test_wide_check_output_reaches_the_fixer_and_a_stopped_run_keeps_its_fixes"
queue: "249"
---

## Change

`stray_guard.run_check_cmd` takes a log path; verify writes the check's whole output to `<state>.check.log` and the result names it as `log`. The fix_checks brief gives the tail and that path. `record_check_failure` settles the round's fixes before the check_still_failing stop when the tree changed since the review.

## Evidence

work incident

## Result

With 3000 chars of check output after the failing path, the path is in the log the fixer reads, and the stopped run lists the fix as fixed with none open.

## Watch

-

## Back-out

Revert the commit.

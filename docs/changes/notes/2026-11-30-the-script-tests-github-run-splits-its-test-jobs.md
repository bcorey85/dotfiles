---
type: "Change"
change_type: "changed"
title: "The script-tests GitHub run splits its test jobs over six parts"
description: "The script-tests GitHub run splits its test jobs over six runners, and one final job checks that the parts together ran every test."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-30T12:36:16-06:00"}
seq: 5
kind: "fix"
components: ["script/parallel-tests", "script/tests-run", "script/suite-receipt"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_suite_parts.py::SuitePartsTest.test_the_parts_run_every_test_once_and_their_reports_check_to_the_single_run_total"
---

## Change

`bash tests/run.sh --part I/N --report FILE` runs every Nth test job and writes a one-line report; it writes no suite receipt. The workflow runs six parts, one runner each. The final job `script-tests` runs `python3 tests/suite_parts.py check` over the reports and fails when a part failed, was cancelled, is absent or ran no test, or when the jobs differ from the full list. `docs/script-tests-run.md` says how to change the part count. `suite_receipt.py` is changed in its docstring only.

## Evidence

Census of GitHub job times: the single job of run 46475912647 took 835 s for 9360 tests.

## Result

The slowest part took 188 s in run 46483723914 (9364 tests) and 232 s in run 46485258139 (9365 tests). Each time includes the runner's setup.

## Watch

Read the slowest part's time in the job list of a run when a test file grows; `docs/script-tests-run.md` says how to refresh the heavy-file list.

## Back-out

Revert the workflow to one job that runs `bash tests/run.sh`, and remove `tests/suite_parts.py`, its test and the `--part` argument.

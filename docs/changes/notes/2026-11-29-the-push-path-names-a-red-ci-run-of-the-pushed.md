---
type: "Change"
change_type: "added"
title: "The push path names a red CI run of the pushed branch and master"
description: "pull_keep_index prints the latest CI conclusion of the checked-out branch and of the default branch after the pull, as advice."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T05:18:15-06:00"}
seq: 3
kind: "fix"
components: ["script/pull-keep-index", "script/branch-ci", "script/ci-run"]
evidence: ["failing run"]
watches: []
test: "tests/scripts/test_pull_keep_index.py::PullKeepIndexTest::test_a_failed_run_on_the_pushed_branch_is_named_after_the_pull_and_the_exit_is_0"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`pull_keep_index.py`, which every push line runs right before the push, prints one line for each workflow among the last 20 runs of the checked-out branch and then of the default branch: workflow, run id, short hash and conclusion. A newest run that is in progress, cancelled, neutral or stale is named together with the last run that has a verdict. The lines are advice: the pull, its output and the exit code stay as they were. A repo with no network origin or no `gh` prints nothing; a `gh` that fails or runs past 6 seconds prints one `CI state not read` line. The reader is `ci_state_lines` in `lib/branch_ci.py`; it and `ci_run.read_run` share `ci_run.read_gh_json`.

## Evidence

Run against the old script with a stubbed `gh`, these tests in `test_pull_keep_index.py` failed: `test_a_failed_run_on_the_pushed_branch_is_named_after_the_pull_and_the_exit_is_0`, `test_a_failed_run_on_master_is_named_when_another_branch_is_pushed` and `test_the_pull_output_and_exit_code_do_not_depend_on_what_gh_answers`. `test_branch_ci.py` and `ReadGhJsonTest` in `test_ci_run.py` read a module and a function that did not exist. After the change `test_branch_ci.py`, `test_pull_keep_index.py`, `test_ci_run.py` and `test_land_lane.py` pass. The review added tests for the shared time limit, a detached HEAD, gh's empty stdin and a reader that raises; the branch-end refactor moved two tests and renamed one exception. No test calls GitHub.

## Result

A red master shows on the next pull of any branch, from its first red run. One live read of two branches took about 1.2 seconds.

## Watch

None.

## Back-out

Revert the change to `pull_keep_index.py` and `ci_run.py` and delete `lib/branch_ci.py` and its test.

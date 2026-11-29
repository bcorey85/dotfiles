---
type: "Change"
change_type: "fixed"
title: "ci-gate: satisfied only by a green run on the reviewed head"
description: "full_check.run with a named CI run writes a satisfied receipt only when GitHub reports that run completed, successful and on HEAD, with a work tree equal to HEAD apart from the log and the notes paths."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T21:18:17-06:00"}
seq: 6
kind: "fix"
components: ["shared/ci-run", "script/full-check"]
evidence: ["tests/scripts/test_ci_run.py", "tests/scripts/test_full_check.py"]
watches: []
test: "tests/scripts/test_full_check.py::FullCheckTest::test_a_ci_run_that_does_not_verify_writes_an_unsatisfied_row_with_the_reason"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

The CI gate wrote a satisfied full-check receipt for any text, so a red, pending or unknown run counted as a verified
tree. `lib/ci_run.py` now reads the named run with `gh run view` and the receipt is satisfied only for a completed,
successful run on HEAD's sha with the work tree equal to HEAD apart from the log and the notes paths. Any other state
writes an unsatisfied row whose result says why.
`full_check.NOT_VERIFIED_SEPARATOR` joins the CI-gate result and that reason.
The `full_check.run` docstring states both results, and the `review_loop_script.py` docstring lists the suffixed form.

## Evidence

Tests: tests/scripts/test_ci_run.py::RunStateTest::test_a_green_run_on_another_sha_is_a_reason,
tests/scripts/test_ci_run.py::RunStateTest::test_a_pending_run_is_a_reason,
tests/scripts/test_ci_run.py::RunStateTest::test_a_red_run_is_a_reason,
tests/scripts/test_ci_run.py::UnreadableRunTest::test_each_unreadable_run_is_a_reason_that_says_what_happened,
tests/scripts/test_ci_run.py::RunIdTest::test_a_text_with_no_id_or_two_ids_is_a_reason_and_makes_no_gh_call,
tests/scripts/test_ci_run.py::WorkTreeTest::test_a_dirty_tree_is_a_reason_of_its_own,
tests/scripts/test_full_check.py::FullCheckTest::test_a_ci_run_that_does_not_verify_writes_an_unsatisfied_row_with_the_reason,
tests/scripts/test_full_check.py::FullCheckTest::test_no_ci_run_makes_no_gh_call.

## Result

Each of the five states writes the finished row with the right satisfied value and the reason in the result.

## Watch

A CI run text that names no id leaves the receipt unsatisfied, and the review loop still converges; callers must put `run <id>`, the run URL or the id alone in it.
A /code resume after an unverified result can drop `--ci-gate`, since its skill step reads the result without the
suffix; agent-evals-6b queues that follow-up.

## Back-out

Revert the commit.

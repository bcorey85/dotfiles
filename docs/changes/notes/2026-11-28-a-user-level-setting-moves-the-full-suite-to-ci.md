---
type: "Change"
change_type: "fixed"
title: "A user-level setting moves the full suite to CI and lets a lane push its own branch"
description: "With the user-level suites-on-GitHub file on, the full check and every whole-suite test command are left out of a review, and a lane pushes its own branch before the review so a CI run can exist."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T23:48:02-06:00"}
seq: 7
kind: "fix"
components: ["agent/review-loop", "script/full-check", "script/git-discipline-gate", "script/suites-on-github", "script/lane-push"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_suites_on_github.py::test_each_bad_shape_gives_off, tests/scripts/test_suites_on_github.py::test_no_value_of_the_variable_turns_the_setting_on_with_no_file_or_an_off_file, tests/scripts/test_full_check.py::test_the_setting_skip_runs_no_command_and_marks_the_row_skipped_by_the_setting, tests/scripts/test_full_check_gate.py::test_a_loop_step_with_the_setting_on_starts_no_check_and_no_base_run, tests/scripts/test_full_check_gate.py::test_a_named_run_with_every_command_left_out_stops_nothing_and_starts_no_base_run, tests/scripts/test_full_check_receipt.py::test_every_reader_but_the_hand_back_gate_refuses_it_with_its_own_text, tests/scripts/test_suite_receipt.py::test_a_full_check_the_setting_skipped_gives_no_green, tests/scripts/test_git_discipline_gate.py::test_a_lane_pushes_its_own_branch_with_the_setting_on, tests/scripts/test_git_discipline_gate.py::test_the_same_pushes_are_refused_with_the_setting_off_or_absent, tests/scripts/test_git_discipline_gate.py::test_a_branch_whose_name_differs_only_in_case_is_another_branch"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

A machine whose user wants no local full suite had no setting for it: each review needed `--skip-gate full-check`, the base run and a whole-suite test command still started, and push rule 8 refused the push that a CI run needs. `lib/suites_on_github.py` now reads one root-owned file, `/etc/claude-toolkit/suites-on-github`: the first line `on`, each later line a branch that is never exempt. Any other content, a symlink, another owner or a group or world writable file or parent folder reads as off. `SUITES_ON_GITHUB_OFF`, set to any non-empty value, forces it off.

With the setting on, `full_check.run` starts no command and writes a satisfied receipt row marked `skipped` with `skipped_by: setting`, which only the review loop's hand-back gate accepts. The scoped and named test runs leave out each test command that is not targeted and name it in the result. A repo with `Full suite: CI` keeps its local check unless that command is itself a full suite. Push rule 8 lets a lone plain `git push origin <branch>` through when the branch is the linked worktree's own lane branch and is not main, master, origin's default or a never-exempt branch.

## Evidence

agent-evals queue item `a-suites-on-github-setting-that-full-check-the`: read against the scripts, its three Done when parts each failed before this change except the skipped full check.

## Result

Each test named above failed before the code and passes after. With the setting off, every refused push keeps its denial text byte for byte.

## Watch

None: the setting is off on every machine until the user creates the file.

## Back-out

Revert the change; every review runs the local full check again and push rule 8 refuses a push of code changed since the review.

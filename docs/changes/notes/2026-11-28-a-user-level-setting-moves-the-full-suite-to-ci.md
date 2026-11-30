---
type: "Change"
change_type: "fixed"
title: "A user-level setting moves the full suite to CI and lets a lane push its own branch"
description: "With the user-level suites-on-GitHub file on, the full check and every command not on a named list are left out of a review, and a lane pushes its own branch before the review so a CI run can exist."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T23:48:02-06:00"}
seq: 7
kind: "fix"
components: ["agent/review-loop", "script/full-check", "script/git-discipline-gate", "script/suites-on-github", "script/lane-push"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_suites_on_github.py::test_each_bad_shape_gives_off, tests/scripts/test_suites_on_github.py::test_no_value_of_the_variable_turns_the_setting_on_with_no_file_or_an_off_file, tests/scripts/test_full_check.py::test_the_setting_skip_runs_no_command_and_marks_the_row_skipped_by_the_setting, tests/scripts/test_full_check_gate.py::test_a_loop_step_with_the_setting_on_starts_no_check_and_no_base_run, tests/scripts/test_full_check_gate.py::test_a_named_run_with_every_command_left_out_stops_nothing_and_starts_no_base_run, tests/scripts/test_full_check_receipt.py::test_every_reader_but_the_hand_back_gate_refuses_it_with_its_own_text, tests/scripts/test_suites_on_github.py::test_a_whole_suite_command_is_left_out, tests/scripts/test_suites_on_github.py::test_a_package_manager_or_make_script_is_left_out_lint_and_tests, tests/scripts/test_suites_on_github.py::test_only_quiet_verbose_and_exit_first_may_stand_before_the_file, tests/scripts/test_suites_on_github.py::test_a_test_step_with_an_assignment_or_env_is_left_out, tests/scripts/test_suites_on_github.py::test_an_argument_file_word_is_left_out, tests/scripts/test_suite_receipt.py::test_a_full_check_the_setting_skipped_gives_no_green, tests/scripts/test_git_discipline_gate.py::test_a_lane_pushes_its_own_branch_with_the_setting_on, tests/scripts/test_git_discipline_gate.py::test_the_same_pushes_are_refused_with_the_setting_off_or_absent, tests/scripts/test_git_discipline_gate.py::test_a_branch_whose_name_differs_only_in_case_is_another_branch"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

A machine whose user wants no local full suite had no setting for it: each review needed `--skip-gate full-check`, the base run and a whole-suite test command still started, and push rule 8 refused the push that a CI run needs. `lib/suites_on_github.py` now reads one root-owned file, `/etc/claude-toolkit/suites-on-github`: the first line `on`, each later line a branch that is never exempt. Any other content, a symlink, another owner or a group or world writable file or parent folder reads as off. `SUITES_ON_GITHUB_OFF`, set to any non-empty value, forces it off.

With the setting on, `full_check.run` starts no command and writes a satisfied receipt row marked `skipped` with `skipped_by: setting`, which only the review loop's hand-back gate accepts. The scoped and named test runs, and the local check of a repo with `Full suite: CI`, run a command only when each of its steps, apart from a folder move or an assignment-only step, meets a named condition (`may_run_locally`). The scoped and named test runs name each command left out. The stray-file gate gives no verdict on a run that did not fail when the setting left a command out of it. A lint step starts with `ruff check`, `eslint`, `mypy`, `pyright`, `tsc`, `shellcheck`, `cargo clippy` or `go vet`. A test step starts with a listed runner, names a present test file first (`tests/parallel_tests.py` takes file names), and has no assignment, folder word, `@` word or ignore flag. Package-manager and make scripts go to CI, and so do a `-k` run that names no test file first, and dotted unittest, package and folder runs. Push rule 8 lets a lone plain `git push origin <branch>` through when the branch is the linked worktree's own lane branch and is not main, master, origin's default or a never-exempt branch. The review loop's module docstring names the skipped result, `not run (skipped by the suites-on-GitHub setting)`.

## Evidence

agent-evals queue item `a-suites-on-github-setting-that-full-check-the`: read against the scripts, its three Done when parts each failed before this change except the skipped full check.

## Result

Each test named above failed before the code and passes after. Over the 19,980 single-line Bash commands in this machine's 1,500 newest transcripts, 946 run tests and the helper lets one through, a capped single test file. The Quality check lines of dotfiles, agent-evals and agent-ledger-dev are all left out. Known limits, by reading: a later flag or a runner's own config can widen a run that names a test file first (`pytest tests/test_x.py --pyargs pkg`, `addopts` in `pytest.ini`), and a lint program's own plugin or config is not read. The fix pass's stray-file gate reads the setting again after its run, so a setting file the user switches off during that one run still lets a left-out command read as passed. With the setting off, every refused push keeps its denial text byte for byte.

## Watch

None: the setting is off on every machine until the user creates the file.

## Back-out

Revert the change; every review runs the local full check again and push rule 8 refuses a push of code changed since the review.

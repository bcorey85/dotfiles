---
type: "Change"
change_type: "added"
title: "The suite hook denies a full suite for a one-script change"
description: "A full-suite Bash call in a toolkit checkout is denied while the uncommitted change is one script and its test file, and the text names the scoped run."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T04:48:09-06:00"}
seq: 3
kind: "fix"
components: ["script/memory-cap-scope", "script/inline-interpreter-hint", "script/one-script-change"]
evidence: ["incident", "tests"]
watches: []
test: "tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_a_full_suite_is_denied_with_the_scoped_run_named"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`lib/one_script_change.py` (new) reads the uncommitted change of a toolkit checkout and answers the pair when it is one script under `claude/.claude/scripts` (not its `lib/`, not Markdown) plus its `tests/scripts/test_<stem>.py`; files under `docs/` do not count. `memory_cap_scope.full_suite_places` answers where each full-suite step of a command runs, and no place in doubt. `inline_interpreter_hint.py` denies on the pair, after the inline deny and before the foreground full-suite deny, in a background call and a subagent call too. The text names the test run through `parallel_tests.py`, then `lint.sh` on both files.

A branch of several scripts with one script uncommitted is denied on its uncommitted diff. A committed tree passes. `full_check.py` and `land_lane.py` run the suite as a subprocess, which no hook sees.

## Evidence

Incident: twice in one session the main session ran the whole suite after a change to one gate script and its test file.

Tests:

- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_a_full_suite_is_denied_with_the_scoped_run_named`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_each_way_to_start_the_suite_is_denied`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_background_subagent_and_forced_cap_calls_are_denied_too`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_a_host_with_no_scope_is_denied_too`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_other_shapes_of_the_pair_are_denied`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_each_command_in_the_reason_passes_the_hook`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_the_reason_tells_each_reader_what_to_do_and_names_no_opt_out`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_a_change_that_is_not_the_pair_passes`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_a_repo_that_is_not_a_toolkit_checkout_passes`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_an_unborn_head_and_a_folder_in_no_repo_pass`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_a_place_in_doubt_passes`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_no_working_folder_or_a_relative_one_passes`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_a_targeted_run_and_text_that_names_the_suite_pass`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_an_inline_interpreter_call_keeps_the_inline_text`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_a_failing_git_status_is_reported_and_the_foreground_deny_answers`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_a_call_that_is_no_full_suite_step_passes_with_no_deny`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_a_cd_followed_by_an_ampersand_keeps_the_folder_placed_commands_gives`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_a_merge_before_the_suite_is_judged_on_the_tree_before_it`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_the_first_place_that_qualifies_decides`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_a_committed_pair_leaves_a_clean_tree_and_passes`
- `tests/scripts/test_one_script_change.py::OneScriptChangeTest::test_a_failing_git_verify_gives_no_scoped_deny_and_no_check_failure`
- `tests/scripts/test_memory_cap_scope.py::FullSuitePlacesTest::test_a_memory_scope_keeps_the_place_of_the_suite`
- `tests/scripts/test_memory_cap_scope.py::FullSuitePlacesTest::test_a_unittest_pattern_of_the_whole_folder_keeps_its_place`
- `tests/scripts/test_memory_cap_scope.py::FullSuitePlacesTest::test_each_full_suite_form_has_its_place`
- `tests/scripts/test_memory_cap_scope.py::FullSuitePlacesTest::test_the_form_without_a_toolkit_suite_has_no_place`
- `tests/scripts/test_memory_cap_scope.py::FullSuitePlacesTest::test_a_targeted_run_has_no_place`
- `tests/scripts/test_memory_cap_scope.py::FullSuitePlacesTest::test_a_form_in_doubt_has_no_place`
- `tests/scripts/test_memory_cap_scope.py::FullSuitePlacesTest::test_a_cd_moves_the_place_and_each_suite_step_has_its_own`
- `tests/scripts/test_memory_cap_scope.py::FullSuitePlacesTest::test_an_unread_folder_or_a_command_that_cannot_be_split_has_no_place`
- `tests/scripts/test_memory_cap_scope.py::FullSuitePlacesTest::test_a_wrapper_in_front_of_the_suite_keeps_its_place`
- `tests/scripts/test_memory_cap_scope.py::FullSuitePlacesTest::test_a_python_module_runner_has_the_start_folder_as_its_place`
- `tests/scripts/test_memory_cap_scope.py::FullSuitePlacesTest::test_a_separate_word_option_keeps_the_place`

## Result

With `ONE_SCRIPT_CHANGE_HOOK` naming the hook at `8186e3ea9`, every deny test fails.

## Watch

—

## Back-out

Revert the change; a one-script change runs the whole suite again.

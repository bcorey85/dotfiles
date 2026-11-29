---
type: "Change"
change_type: "fixed"
title: "One command prints the weekly usage percent the status line shows"
description: "The status line saves its weekly reading, and statusline-command.sh --weekly prints the saved percent, reset time and reading age, or says plainly why it cannot."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T20:43:37-06:00"}
seq: 5
kind: "fix"
components: ["script/statusline-command"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_a_render_then_weekly_agree_on_the_percent_reset_and_reading_age, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_the_render_bytes_are_the_same_with_a_working_save_and_a_state_path_that_cannot_be_written, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_the_saved_json_holds_exactly_the_percent_the_reset_and_the_reading_time, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_a_reading_that_cannot_be_printed_gives_its_own_line_with_no_percent_and_exit_1, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_weekly_leaves_the_config_folder_unchanged, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_a_lower_percent_in_the_same_window_and_an_earlier_window_keep_the_saved_bytes, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_a_higher_percent_and_a_later_window_with_a_lower_percent_replace_the_saved_reading, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_the_same_percent_in_the_same_window_is_replaced_only_by_a_newer_reading, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_a_bad_saved_file_is_replaced, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_no_transcript_path_or_a_transcript_that_is_gone_saves_nothing, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_input_with_no_rate_limits_saves_nothing, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_a_render_still_uses_the_fields_jq_printed_before_it_failed_on_a_string_field, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_input_that_jq_fails_on_partway_saves_nothing, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_input_that_jq_fails_on_only_at_the_last_field_saves_nothing_and_renders_as_usual, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_an_array_value_never_runs_as_a_command, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_a_percent_or_reset_time_that_is_not_a_valid_number_is_not_saved, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_a_reset_time_that_is_not_a_whole_number_prints_no_weekly_segment, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_a_saved_reading_with_an_oversized_or_leading_zero_time_is_bad, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_a_five_hour_reset_time_that_is_not_a_whole_number_prints_no_five_hour_segment, tests/scripts/test_statusline_command.py::StatuslineWeeklyTest::test_a_five_hour_window_prints_its_segment"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

The weekly usage percent reached this machine only on the status line's stdin, so a session that needed it read a lane's pane by hand. A render whose input has a weekly percent and reset time, and whose transcript file exists, now saves the seven-day percent, its reset time and the reading time (the transcript's mtime) to `state/usage-limits.json` under the Claude config folder, keeping the later window and, within a window, the higher percent. `statusline-command.sh --weekly` reads that file through the status line's own parse, rounding and duration text and prints `weekly: 63% used, resets in 2d4h, reading 3m old`. A missing or bad file, or a reset that has passed, prints one plain line with no percent and exits 1. The status line's own output is unchanged, whether the save works or fails, except when a field's value is an array: that field and every later one is then left unset, where the old parse could run the array's items as a command. AC4 (same bytes on the same input) is narrowed to exempt such input. AC7 (a lower percent or an earlier window never replaces the saved one) is narrowed to renders that do not overlap: an overlapping pair can leave a real, slightly lower reading until the next render of the higher session.

## Evidence

census

## Result

The toolkit can delete the by-hand pane read of a lane's status line: the weekly percent and reset time are read with `statusline-command.sh --weekly`, and `claude/.claude/scripts/CLAUDE.md` names that as the owner, in the form `test_owner_lines.py` reads.

## Watch

—

## Back-out

Revert the change; the status line saves nothing and `--weekly` is an ordinary render again.

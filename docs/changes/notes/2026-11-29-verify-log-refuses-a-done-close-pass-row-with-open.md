---
type: "Change"
change_type: "added"
title: "verify-log refuses a done close-pass row with open boxes"
description: "verify-log --rows exits 2 and writes nothing for a done row that names a close-pass phase whose counted criteria boxes are open."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T08:50:02-06:00"}
seq: 6
kind: "fix"
components: ["script/verify-log", "script/close-pass-boxes"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_verify_branch_script.py::ClosePassRowTest::test_a_done_row_for_a_close_pass_with_an_open_box_exits_2_names_the_box_and_writes_nothing"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`lib/close_pass_boxes.py` (new) reads a plan's close-pass phases (closing skill `/close-branch`), the top-level unticked boxes of a phase that count (not N/A, deferred or under Manual Verification, none inside a code fence), and the phase number a row item names. `verify-log --rows` refuses a `done` row that names a close-pass phase with an open counted box: exit 2, each box named as `<plan>:<line> <text>`, nothing written. The text tells /close-branch Step 5 to leave the row out and every other caller to tick the boxes or send the row as `partial`. A plan with no close pass, another verdict or another phase gives the old output. A refused row stops the whole batch before any write. A plan that does not parse exits 2 with the parser's own line when a `done` row names a close pass. A criterion row that starts `Phase N` and says `close pass` is read as the close-pass row too. The module relies on its importers for the `lib` search path, as the other lib modules do.

## Evidence

Tests:

- `tests/scripts/test_close_pass_boxes.py`
- `tests/scripts/test_verify_branch_script.py::ClosePassRowTest::test_a_done_row_for_a_close_pass_with_an_open_box_exits_2_names_the_box_and_writes_nothing`
- `tests/scripts/test_verify_branch_script.py::ClosePassRowTest::test_the_refusal_gives_each_caller_its_own_fix`
- `tests/scripts/test_verify_branch_script.py::ClosePassRowTest::test_ticked_boxes_and_only_exempt_open_boxes_log_done_as_before`
- `tests/scripts/test_verify_branch_script.py::ClosePassRowTest::test_a_close_pass_row_with_another_verdict_is_logged_as_before`
- `tests/scripts/test_verify_branch_script.py::ClosePassRowTest::test_a_done_row_for_the_real_close_pass_section_names_its_six_open_boxes_but_not_the_agent_run_box`
- `tests/scripts/test_verify_branch_script.py::ClosePassRowTest::test_a_refused_close_pass_row_stops_the_whole_batch_before_any_write`

## Result

Without the change a done close-pass row with open boxes logs CLEAN.

## Watch

—

## Back-out

Revert the change; a done close-pass row logs whatever its boxes say.

---
type: "Change"
change_type: "fixed"
title: "asks-done --correct accepts an ask the session ruled rejected"
description: "A review resume that overturns an ask its session ruled rejected logs the new answer with `asks-done --correct` and launches the fix run for it, with an open finding joined by `--also-fix`."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T20:45:09-06:00"}
seq: 1
kind: "fix"
components: ["script/review-fix"]
evidence: ["judgment", "rule meter"]
watches: []
test: "tests/scripts/test_review_fix_script.py::ReviewFixScriptTest::test_a_resume_that_overturns_a_session_rejected_ask_logs_it_and_fixes_it_with_the_open_finding"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`review/review_fix_asks.py` `correct_blocker` lets `asks-done --correct` run when the packet has logged answers and no fix run was printed, until that packet's fix run launches. The first print removes a stale run-folder findings file and prints the launch line, which takes `--also-fix` for an open finding. The `correct_open` state key is gone, and the owner line in `scripts/CLAUDE.md` no longer names it. A retry with changed answers names `--correct --packet <id>`. The refusal while another packet's fix run is pending names that run's launch line. `asks-done --correct` that needs a launch line and finds no repo refuses before it logs a row. `--correct` on a packet with accepted asks, or with a printed launch line, and no pending run refuses with the replaced-run line. The refusal at stage `redispatch` or `plan-impact` names the stage and claims nothing about what is open. Before `--correct` writes over or deletes a findings file that holds another packet's asks, it moves that file to a new name in the same folder and prints its path and packet id. The hint to use `--correct` now shows only when the current packet was ruled last or the call names it. The carry-over half of `new_state` moved to `review_fix_state.py`. `store_pending_fix_run` writes the findings file, its owner packet and the pending launch line for both the first print and the later sync. The docstring of `correct_blocker` names which answers leave `--correct` open with no printed run. A packet with a plain ask and a `[user only]` ask is not covered. `--correct` still refuses once the packet's fix run launched.

## Evidence

A capped review ended with one open finding and two asks that its session ruled rejected. The resume accepted one ask with a reword and named the finding. `asks-done` refused the new answer, and `--correct` needed a pending fix run, so neither change was applied.

## Result

The walk test fails before the change and passes after it. It launches the printed line with a fake `claude` and reads both findings in the one coder prompt. Two prompt bullets for the resume were measured and not shipped: RF07 (`--correct` wording) and RF08 (open finding) both scored 9/9 on and 9/9 off on Sonnet, three levels, three runs each.

## Watch

Read the next resume that overturns a session ruling for an `asks-done --correct` call and one fix run.

## Back-out

Restore `correct_blocker`, `command_correct_asks` and the `correct_open` key in `review_fix_asks.py`, `review_fix_state.py` and `lib/review_fix_names.py`.


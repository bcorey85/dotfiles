---
type: "Change"
change_type: "fixed"
title: "Hillclimb list and check hold one transcript at a time and skip stale files"
description: "hillclimb_reads.py renders one transcript at a time, renders no transcript last written before the window, and prints count lines in place of a line for each item with no row and each other file."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-30T09:47:57-06:00"}
seq: 4
kind: "fix"
components: ["script/run-rendering", "script/hillclimb-reads", "script/lane-sessions", "script/reader-compaction", "script/run-transcripts"]
evidence: ["tests", "live check"]
watches: []
test: "tests/scripts/test_run_rendering.py::OneRenderingAtATimeTests::test_no_two_transcript_renderings_are_alive_during_list_and_check, tests/scripts/test_run_rendering.py::StaleFileTests::test_a_transcript_written_before_the_window_prints_no_page_in_list_or_check, tests/scripts/test_run_rendering.py::CountLineTests::test_list_prints_one_count_line_for_items_with_no_row_and_one_for_other_files"
---

## Change

`lib/run_rendering.py` holds the rendering of a hillclimb run and keeps the text of one transcript at a time. `list` and `check` render no transcript last written before `--since`. Lane discovery skips old fork parents and old copies of the session's own transcript; it searches an old lane file up to 4 MiB, and a forked lane's live file whole. A note names each session where a search stopped. `list` prints one count line for items with no row in the window and one for files that are not transcripts.

## Evidence

`list` with no window on an orchestrating session was killed at the 6 GB cap (exit 137, 6.27 GB resident), and a window list printed over 3,000 lines for items with no row.

## Result

Session 74021271, each run under a 6 GB cap.

| run | code | exit | seconds | peak |
|---|---|---|---|---|
| window 13:00Z to 13:27Z | Phase 1 | 0 | 41 | 393 MiB |
| window 13:00Z to 13:27Z | this phase | 0 | 17 | 412 MiB |
| no window | before (from the ticket, not rerun) | 137 | not recorded | 6.27 GB |
| no window | this phase | 0 | 292 | 603 MiB |

The window lists name the same items with pages, page counts, shared blocks and groups. The printed list went from 7,105 lines to 105, of which 43 are the two count lines and 41 lane-search notes. 146 tests in five files pass.

## Watch

The lane-search notes of the next run: a lane found only by its first branch, or by any branch in an old fork, joins no run when that branch lies past 4 MiB.

## Back-out

Revert the Phase 2 commit.

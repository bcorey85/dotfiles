---
type: "Change"
change_type: "added"
title: "A command counts the mechanical waste in the transcripts of a hillclimb run"
description: "hillclimb_waste.py prints each mechanical waste moment of the transcripts of a hillclimb run, with file, rows, times and its own cost, and keeps the moments the harness causes apart."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-30T10:46:11-06:00"}
seq: 5
kind: "fix"
components: ["script/hillclimb-waste", "script/transcript-waste", "script/bash-opened-paths", "skill/hillclimb"]
evidence: ["tests", "live check"]
watches: []
unmeasured: "the new skill step and the exception to the transcript ban had no meter run; a planted-fixture round follows"
test: "tests/scripts/test_hillclimb_waste.py::HillclimbWasteTests::test_a_run_prints_both_sections_with_file_rows_times_and_cost, tests/scripts/test_transcript_waste.py::FailedPollTests::test_a_poll_and_an_edit_that_breaks_it, tests/scripts/test_transcript_waste.py::OversizedRereadTests::test_a_re_read_after_a_compaction_by_read_and_by_sed"
---

## Change

`tools/hillclimb_waste.py <run>` prints each mechanical moment of a run: a call repeated with the same result, a failed call and its retry, a poll, an oversized result, a file read again after a compaction, a report delivered more than once. The rules live in `lib/transcript_waste.py`, which is not tied to a run; `lib/bash_opened_paths.py` names the files a shell command opens. The command writes no file and takes no page from a reader.

`/hillclimb` runs it after `list` and before the readers, and takes each line as a moment. The skill's ban on opening a transcript by script names it as the one exception. The skill's `list` sentence now says that it prints each item that has a page or is gone, and a count of the rest. No line of the reader brief changed.

Three functions are renamed, because the duplicate-code check refuses a name two toolkit files define: `judge_rendered_item`, `result_part_text` and `waste_report_lines`. Nothing they do changed.

The repeat grouping, the sed options and the delivery lists are simpler with the same result, and moments that tie on rows now print in a fixed order.

## Evidence

Readers were the only way to find waste a script can count.

## Result

Run 2969aa165e38 (session 74021271, window 13:00Z to 13:27Z), under a 6 GB cap: exit 0, 10 s, 42 MiB. `moments: 50 (13 harness-caused)`, `transcripts: 11 read, 3098 not opened`, no line that did not parse, `shell steps not read: 392`.

| kind | moments |
|---|---|
| oversized | 16 |
| re-read after a compaction | 12 |
| failed call | 7 |
| delivery | 5 |
| not started | 4 |
| compact file reference | 4 |
| poll | 2 |
| repeat | 0 |

The run with no window, once: exit 0, 90 s, peak 55 MiB.

Of the plan's examples, both `free -m` polls, four of its nine re-reads, the file references and the report copies print. Not mechanical: a2de9eb #129 (a test run), #141 and a9901626 #113 (a heredoc writes a script, python runs it), a2de9eb #147 (the file was only searched before), the chained `verify-prep --help` and the `prompt_snapshot` row #6508. a9901626 #142 is a hook denial that opened nothing, and prints as a failed call. No command run three times with one result was found on the window.

484 tests in ten files pass.

Reader tokens on that window, Sonnet readers, read from the readers' own transcripts (fresh is input plus cache creation). How the before figure was counted is not recorded.

| | readers | pages | fresh | cache read |
|---|---|---|---|---|
| before | 28 | 195 | 2.4M | 15.9M |
| after, every reader | 24 | 124 of 127 | 2.02M | 13.81M |
| after, without the stopped t7 reader | 23 | not counted | 1.97M | 13.58M |

The row without the stopped reader takes out its tokens only; t7 pages 1 to 16 were read by that reader alone.

The after run is incomplete: `check` exits 1 with 10 of 10 transcripts and 124 of 127 pages read, and group shared1 is unread, so the after numbers are a floor. The run was listed by the base code and read by the new code. The pair measures no token saving, and this run is no evidence for the page count, the memory or the moments above.

- Reader t7 stopped at page 17 of 23 and gave no cause. Its report ended with the `stopped at page` line the brief requires and did not claim done. A second reader on t7 read pages 17 to 23. The first one's moments are kept.
- The reader on shared1 read nothing. The run was listed with the base code and names 5 shared blocks that the new pages no longer hold, so `next` stopped with "gone from the disk". The base code has the same stop. The 3 pages left in that group are unread. No second reader was started on it.
- The second t7 reader saw page 17 cut: `next` with no quote reprints a page with exit 1, and the harness showed 10,040 characters of it. The first reader had read that page whole.

## Watch

The `shell steps not read` count of the next run: a re-read through a step the shell reader cannot split makes no moment.

## Back-out

Revert the Phase 4 commit for the skill step, and the Phase 3 commit for the command.

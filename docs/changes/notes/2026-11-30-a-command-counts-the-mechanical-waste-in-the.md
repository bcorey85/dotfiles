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

## Watch

The `shell steps not read` count of the next run: a re-read through a step the shell reader cannot split makes no moment.

## Back-out

Revert the Phase 4 commit for the skill step, and the Phase 3 commit for the command.

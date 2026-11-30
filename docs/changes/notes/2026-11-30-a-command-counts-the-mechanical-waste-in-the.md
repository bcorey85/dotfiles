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

The reader run was on 7fbcbbdcb. Of this branch's own files only a docstring (`lane_sessions`) and docs differ since; the merge of origin/master (efd674f68) came after it too.

Run 0622b7786b16 (session 74021271, window 13:00Z to 13:27Z), under a 6 GB cap: exit 0, 10 s, 42 MiB. `moments: 50 (13 harness-caused)`, `transcripts: 78 read, 3098 not opened`, no line that did not parse, `shell steps not read: 413`.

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

Of the plan's examples, both `free -m` polls, four of its nine re-reads, the file references and the report copies print. Not mechanical: a2de9eb #129 (a test run), #141 and a9901626 #113 (a heredoc writes a script, python runs it), a2de9eb #147 (the file was only searched before), the chained `verify-prep --help` and the `prompt_snapshot` row #6508. a9901626 #142 is a hook denial that opened nothing, and prints as a failed call.

The command run again with the same result is `merge_built_page.py --check /home/brandon/dotfiles-hillclimb-reads` in lane 96962f04, four times: calls #5976, #5982, #6319 and #6334 (results #5978, #5984, #6320 and #6335), 13:00:51Z to 13:11:17Z. Each is one step of a chained call whose other steps differ, so the four calls have four keys. A chain has one result text, and the four texts differ. The check's own line is the same each time. The first call of each pair checked a merge not yet committed, the second the commit (a5ffbd209, then 070cce0a1). By the Repeat rule (one key, the same result) it is not mechanical, and the command prints no repeat for it.

261 tests in the ten test files of this change pass on 7fbcbbdcb.

`list` on that window: exit 0, 17 s, peak 420 MiB, 10 transcripts, 127 pages, 19 groups.

Reader tokens on that window, 19 Sonnet readers, one for each group, read from the readers' own transcripts (fresh is input plus cache creation). How the before figure was counted is not recorded, so the pair measures no exact saving.

| | readers | pages | fresh | cache read |
|---|---|---|---|---|
| before | 28 | 195 | 2.4M | 15.9M |
| after | 19 | 127 of 127 | 1.88M | 13.54M |

`check` exits 0: 10 of 10 transcripts and 127 of 127 pages read, every read page quoted, no bench child left out. No reader stopped, no second round was needed, and the harness cut or stored none of the 190 tool results the readers got. `list` and `check` each print 41 times that the lane search stopped at 4194304 bytes of a session file; which files was not checked.

An earlier run, 2969aa165e38, was listed by the base code and ended incomplete at 124 of 127 pages; it is no evidence for these numbers.

## Watch

The `shell steps not read` count of the next run: a re-read through a step the shell reader cannot split makes no moment.

A run with a forked lane (`herdr-worktree --fork`): a moment before the fork is expected to print once under the parent and once under the fork. Read from the code only, not verified on a real forked transcript.

## Back-out

Revert the Phase 4 commit for the skill step, and the Phase 3 commit for the command.

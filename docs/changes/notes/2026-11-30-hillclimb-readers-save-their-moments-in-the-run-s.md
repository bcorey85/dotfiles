---
type: "Change"
change_type: "added"
title: "Hillclimb readers save their moments in the run's moments file"
description: "Readers save moments with quotes through the moments verb, hillclimb_waste.py saves its mechanical rows, and check names each group with no saved list."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-30T15:30:06-06:00"}
seq: 7
kind: "fix"
components: ["skill/hillclimb", "script/hillclimb-reads", "script/hillclimb-waste", "script/reader-moments"]
evidence: ["tests", "live check"]
watches: []
test: "tests/scripts/test_hillclimb_waste.py::HillclimbWasteTests::test_two_runs_on_one_run_id_save_each_printed_moment_once"
---

## Change

`hillclimb_reads.py moments <run> <group>` saves JSON moment lines in `moments.jsonl` of the run folder, mode 0600, through `lib/reader_moments.py`. A quote that is not on its page saves nothing. `--done` closes a group's list and is refused while a page is unread. `check` exits 1 for a group with no list, and prints the file's path, the count of each group and of each kind. `hillclimb_waste.py` saves each printed moment once as a `mechanical` row. The reader brief now holds the one waste list, with a kind word on each line, and a reader returns one line. `## Find the moments` and the waste check of the report read the file.

## Evidence

Tests in `test_hillclimb_reads.py` and `test_hillclimb_waste.py`. A scratch run: a saved moment is in the file with its quote, `check` names its path and counts, `--done` with an unread page exits 1.

## Result

No reader run yet. The reader brief also gains one sentence: a reader that takes over a group whose pages were all quoted reads each listed page with `show` before `--done` (unmeasured).

## Watch

The next hillclimb run: groups with no saved list, and kinds outside the brief's words on the `kinds` line.

## Back-out

Revert the Phase 2 commit.

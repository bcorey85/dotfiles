---
type: "Change"
change_type: "added"
title: "Hillclimb hotfix Phase 3: steering files and their answers"
description: "Hillclimb check lists the steering files a run loaded and the steering verb holds an answer for each long one."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-11-30T15:57:11-06:00"}
seq: 8
kind: "fix"
components: ["script/hillclimb-reads", "skill/hillclimb", "shared/script-utils"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_hillclimb_reads.py::HillclimbReadsCase::test_check_lists_toolkit_steering_files_and_steering_holds_an_answer_for_each_long_one"
---

## Change

`hillclimb_reads.py check` prints the toolkit steering files the run loaded with their line counts and marks each over the line limit, and a count of git-ignored files it left out. The new `steering` verb reads one JSON line per file and exits 1 until each marked file has an answer. The line limit and count moved to `lib/steering_limit.py`, shared with the CLAUDE.md line-count gate. `read_run_store.numbered_json_objects` is the shared reader of JSON lines in the hillclimb modules. Eight functions of the hillclimb modules got names that no other script defines, as `tests/duplicate_code.py` requires.

## Evidence

judgment

## Result

A hillclimb report shows the first line of `check` and of `steering`, and a marked file with no answer makes the report incomplete.

## Watch

-

## Back-out

Revert the Phase 3 change to hillclimb_reads.py, transcript_pages.py, run_transcripts.py, claudemd_linecount.py, script_utils.py and the hillclimb skill, and remove lib/steering_*.py.

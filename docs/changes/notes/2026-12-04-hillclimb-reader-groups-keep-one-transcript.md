---
type: "Change"
change_type: "fixed"
title: "Hillclimb reader groups keep one transcript together and warn when mid-transcript"
description: "A transcript that fits one group is never split, longer transcripts split at turn boundaries, and a mid-transcript group prints a header naming the earlier pages it does not hold."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-04T11:56:59-06:00"}
seq: 1
kind: "fix"
components: ["skill/hillclimb", "script/hillclimb-reads"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_page_groups.py::PageGroupsTests::test_a_transcript_that_fits_one_group_is_never_split"
---

## Change

`lib/page_groups.py` packs waiting pages at the item level so any transcript that fits one group (`MAX_GROUP_PAGES`, `MAX_GROUP_CHARS`) is never split across groups. Transcripts longer than one group split at turn-start pages computed in `lib/transcript_pages.py` and passed through `lib/run_rendering.py`. When `hillclimb_reads.py next` prints a page of a range starting after page 1, `lib/page_print.py` adds a header line naming the earlier pages outside the group, and `skills/hillclimb/reader-brief.md` instructs readers never to file a moment resting on a page outside their group.

## Evidence

Unit tests in `tests/scripts/test_page_groups.py` (unsplit single-group transcript, turn-boundary split) and `tests/scripts/test_hillclimb_reads.py` (mid-transcript header line on `t2`, unsplit 7-page subagent groups).

## Result

All 186 tests across `test_page_groups.py`, `test_transcript_pages.py`, `test_run_rendering.py`, and `test_hillclimb_reads.py` pass, and `tests/lint.sh` is clean.

## Watch

Next hillclimb run: zero false defects filed on mid-transcript pages.

## Back-out

Revert the `page_groups.py`, `transcript_pages.py`, `run_rendering.py`, `page_print.py`, and `hillclimb_reads.py` commit.

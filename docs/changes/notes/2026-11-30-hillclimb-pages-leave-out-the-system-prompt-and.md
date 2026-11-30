---
type: "Change"
change_type: "changed"
title: "Hillclimb pages leave out the system prompt and tool schema rows"
description: "Four row kinds (api-request-blob, api-request-shape, prompt_snapshot, deferred_tools_record) print their header line only and count as left out under their kind."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-30T09:03:50-06:00"}
seq: 3
kind: "fix"
components: ["script/transcript-pages"]
evidence: ["tests", "live check"]
watches: []
test: "tests/scripts/test_transcript_pages_left_out.py::LeftOutKindTests::test_each_left_out_kind_prints_none_of_its_text_and_is_counted"
---

## Change

The transport rows `api-request-blob` and `api-request-shape` and the attachment rows `prompt_snapshot` and `deferred_tools_record` print their header line only. The bytes of each such row count as left out under its kind, and none of its text enters the shared blocks. Messages, calls, results, skill bodies, CLAUDE.md rows and `api-request` rows print as before.

## Evidence

These rows repeat the system prompt, the tool schemas and earlier blocks of the same transcript. `script_utils.makes_own_calls` already reads an `api-request-blob` row as a repeat. One `prompt_snapshot` row of about 88,000 characters filled pages 25 to 28 of a lane transcript.

## Result

`list` on the fixed window (session 74021271, 2026-11-30T13:00Z to 13:27Z), base 1639bf279 against this phase: 195 pages before, 127 after, over the same 10 transcripts. The quoted-mark fix is in the same phase and its share is not split out. Left out: prompt_snapshot 22 rows, 562,893 bytes; deferred_tools_record 37 rows, 68,249 bytes. Row #6508 of the lane transcript prints as a header line.

The test of the four kinds fails against the old code for each kind. 157 tests in four files pass.

## Watch

The page count of the next hillclimb run, and the `left out` lines of `list` for a kind that holds conversation text.

## Back-out

Revert the Phase 1 commit.

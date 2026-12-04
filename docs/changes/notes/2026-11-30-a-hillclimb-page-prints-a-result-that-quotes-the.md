---
type: "Change"
change_type: "fixed"
title: "A hillclimb page prints a result that quotes the stored mark once"
description: "The page renderer takes a tool result as stored only when its text starts with the stored tag and a header names the file, so a result that quotes the mark prints once."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-30T09:01:30-06:00"}
seq: 2
kind: "fix"
components: ["script/transcript-pages", "script/stored-result"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_transcript_pages_left_out.py::QuotedMarkTests::test_quoting_result_prints_no_stored_line_and_its_text_once, tests/scripts/test_stored_result.py::StoredNameTests::test_text_that_quotes_the_tag_and_a_path_names_nothing"
---

## Change

`lib/stored_result.py` owns the test for a stored tool result and the name of its file. A text is stored when it starts with the stored tag, has an optional artifact line, and then a header line that names the saved file. `lib/transcript_pages.py` reads it. A result that only quotes the tag and a path prints its text once and no stored line. A preview that quotes a second path adds no name.

## Evidence

The old test matched the tag anywhere in a result, so a session that read these scripts printed a second copy of the result or a false missing-file line.

## Result

The page test of a quoting result fails against the old code (1639bf279). 157 tests in four files pass.

## Watch

The next hillclimb run: no "is not in the tool-results folders" line for a result that only quotes the mark.

## Back-out

Revert the Phase 1 commit.

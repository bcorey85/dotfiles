---
type: "Change"
change_type: "fixed"
title: "Keep the primary escape when the text append fails"
description: "A failed escape-text append no longer drops the primary escape row."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T10:20:40-06:00"}
seq: 4
kind: "fix"
components: ["script/escape-rows"]
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_log_escape.py::LogEscapeTest.test_an_unwritable_text_file_still_logs_the_primary_escape_once"
---

## Change

Attempt both appends independently. After the primary append succeeds, count the escape and suppress duplicates even if the text append failed. Report either append failure with exit 4.

## Evidence

The CLI regression test found no primary row before the fix when the escape-text path was unwritable.

## Result

The writer now preserves one primary row and reports the text failure. A failed primary append still leaves the text row if that append succeeded.

## Watch

-

## Back-out

Revert the independent append and primary-row deduplication change.

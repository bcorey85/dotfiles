---
type: "Change"
change_type: "fixed"
title: "read_jsonl keeps a row that holds a Unicode line separator"
description: "read_jsonl splits rows on the newline only, so a row that holds a raw U+2028, U+2029 or U+0085 is no longer lost."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-30T11:00:51-06:00"}
seq: 4
kind: "fix"
components: ["script/script-utils"]
evidence: ["census", "tests"]
watches: []
test: "tests/scripts/test_capture_packets.py::CapturePacketsTest::test_main_tree_keeps_a_report_row_that_holds_a_raw_line_separator"
---

## Change

`read_jsonl` in `lib/script_utils.py` splits the file text on `"\n"` in place of `str.splitlines()`. `splitlines()` also breaks on U+2028, U+2029 and U+0085, which Claude Code writes raw inside a JSON string, so such a row broke into pieces that did not parse and were skipped in silence. A missing file still gives no rows, and a torn or non-object line is still skipped.

## Evidence

Census on 2026-11-30: before the change, of 55,238 transcripts under `~/.claude/projects/`, 42 held a raw separator and `read_jsonl` lost rows in all 42, 78 rows in total. After it, 44 of 55,250 transcripts hold one and 0 rows are lost. Test: `test_main_tree_keeps_a_report_row_that_holds_a_raw_line_separator` in `test_capture_packets.py` runs `capture_packets.main` with `tree` on a transcript whose handback message holds a raw U+2028; it fails without the change.

## Result

A transcript row that holds a raw Unicode line separator is read whole, so `capture_packets tree` finds the coder report in it.

## Watch

-

## Back-out

Restore `splitlines()` in `read_jsonl`.

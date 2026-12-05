---
type: "Change"
change_type: "fixed"
title: "Format hook skips markdown with multiline code spans in lists"
description: "format_files.py skips markdown files containing a multi-line inline code span inside a list item so turn-end formatting leaves untouched lines and list indentation intact."
generated: {"by": "claude-code/gemini-4-neon", "at": "2026-12-04T23:36:15-06:00"}
seq: 23
kind: "fix"
components: ["script/format-changed"]
evidence: ["transcript read", "tests"]
watches: []
test: "tests/scripts/test_format_changed.py::FormatChangedTest::test_markdown_with_multiline_code_span_in_list_is_left_alone"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

Added `has_multiline_code_span_in_list` in `claude/.claude/scripts/lib/format_files.py` and called it from `sort_files`. Outside fenced code blocks, any `.md` file with an unclosed inline backtick code span inside a list item is skipped by `run_formatters`.

## Evidence

In session `agent-evals-watch-action-items` (2026-11-28), editing one paragraph in `INTAKE.md` and `METHOD.md` caused the Stop hook `format_changed.py` to reflow both files and strip list indentation from multi-line inline code spans (14 unrelated lines changed). Queue item: `turn-end-formatter-moves-code-span-lines-out-of`.

## Result

A turn that edits one paragraph of a markdown file containing a multi-line inline code span in a list leaves every other line untouched. Verified by `tests/scripts/test_format_changed.py::FormatChangedTest::test_markdown_with_multiline_code_span_in_list_is_left_alone` (105 tests across `test_format_changed.py` and `test_format_files.py` pass).

## Watch

None.

## Back-out

Revert the `has_multiline_code_span_in_list` check in `claude/.claude/scripts/lib/format_files.py` and its test in `tests/scripts/test_format_changed.py`.

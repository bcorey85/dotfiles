---
type: "Change"
change_type: "changed"
title: "Reuse the source reader in the refactor marker sweep"
description: "The marker sweep uses the shared prose, code, and string-data classification."
generated: {"by": "pi/gpt-5", "at": "2026-12-10T00:01:42-06:00"}
seq: 1
kind: "fix"
components: ["script/sweep-markers"]
evidence: ["judgment"]
watches: []
test: ""
---

## Change

`claude/.claude/skills/refactor/scripts/sweep_markers.py` uses `source_text.line_texts` rather than separately collecting code and comment lines. It masks recognized string literals in code and searches text classified as prose unchanged. Files without a known comment style remain raw text. For symlink targets, the sweep still scans one line at a time: an unmatched quote in a path does not start a multiline string.

## Evidence

judgment

## Result

The 22 existing sweep tests pass, including marker text in prose, strings, and a comment after a closing quote. No test cases added.

## Watch

None set.

## Back-out

Revert this commit.

---
type: "Change"
change_type: "fixed"
title: "bash_ast CLI fallback returns None on ERROR-node parses"
description: "lib/bash_ast.py _parse_via_cli sliced stdout from <?xml to end of output; the tree-sitter CLI prints a summary line after </sources> when the tree has an ERROR node, so ElementTree raised ParseError and parse_bash returned None on CLI-only machines. Slice to the closing </sources> tag instead, matching the wheel path."
generated: {"by": "claude-code/pi", "at": "2026-12-11T08:39:51-06:00"}
seq: 1
kind: "fix"
components: ["script/bash-ast"]
evidence: ["agent-evals#169: CI (wheel) and local (CLI) disagree; git_calls returns [] for any input with an ERROR node on the CLI path"]
watches: []
test: "tests/scripts/test_bash_ast.py::BashAstBypassTest"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`_parse_via_cli` in `claude/.claude/scripts/lib/bash_ast.py` now slices stdout from `<?xml` to the closing `</sources>` tag before `ElementTree.fromstring`, falling back to the rest of stdout when no closing tag exists. The optional `tree_sitter` wheel imports gained `# type: ignore[import-not-found]` (the wheel is optional; the CLI is the fallback).

## Evidence

agent-evals#169, found in the #136 lane: on machines without the Python wheel, `has_error` never fires and `git_calls` returns `[]` for any input whose tree has an ERROR node, while CI (wheel) parses the same input. `tree_sitter_xml.run_tree_sitter` parses the `<sources>` root and never had the bug.

## Result

Verified on a machine with no wheel installed (pure CLI path): an ERROR-node input (`echo 'unterminated` plus a following command) now returns a `program` node from `_parse_via_cli` and `parse_bash`; clean input still parses. `tests/scripts/test_bash_ast.py` passes (7 tests); lint clean.

## Watch

None.

## Back-out

Revert the commit.

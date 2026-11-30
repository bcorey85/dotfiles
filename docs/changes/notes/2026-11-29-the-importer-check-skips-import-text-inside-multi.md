---
type: "Change"
change_type: "fixed"
title: "The importer check skips import text inside multi-line strings"
description: "plan_check.py check no longer reads import text inside a JS template literal or a Rust multi-line or raw string as an importer."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T05:40:14-06:00"}
seq: 7
kind: "fix"
components: ["script/plan-check"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_plan_importer_check.py::ImporterFalseHitTest::test_import_text_inside_a_template_literal_is_no_importer"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

The importer check blanked comments but kept string bodies, so an import line inside a JS template literal, or a Rust raw or multi-line string, failed a sound plan. Those bodies are now blanked with newlines kept.

## Evidence

The rerun branch review reproduced it at the command, decision 26 of `docs/plans/plan-check-tree-1129/03-decisions.md`. It found no real file of that shape.

## Result

The test above fails without the change, and six reader cases pin the strings. The close pass changed only the module docstring of `import_statements.py`. A stray backtick or quote hides later imports, which is a miss. Three shapes are still not blanked, so import text inside them reads as an import and a sound plan can fail: a template literal nested in another, a quoted JS string continued with backslash-newline, and a nested Rust block comment (blanking ends at its first close). No real file of those shapes was seen.

## Watch

—

## Back-out

The block comment branch of `blank_slash_comments` blanks through `blank_text` too. Revert the change; import text inside a multi-line string reads as an import again.

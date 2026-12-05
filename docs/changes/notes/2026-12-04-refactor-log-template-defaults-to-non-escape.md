---
type: "Change"
change_type: "changed"
title: "Refactor log template defaults to non-escape"
description: "LOG_TEMPLATE in refactor_log_input.py defaults to escape: false with no miss_reason or guard so an accepted low nit with no change is not logged as a review escape."
generated: {"by": "claude-code/gemini-4-neon", "at": "2026-12-04T23:13:11-06:00"}
seq: 20
kind: "fix"
components: ["skill/refactor", "script/refactor-log-input"]
evidence: ["transcript read", "tests"]
watches: []
test: "tests/scripts/test_refactor_flow.py::RefactorFlowTest::test_log_template_does_not_write_an_escape_row_by_default"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

Changed `LOG_TEMPLATE` in `claude/.claude/skills/refactor/scripts/refactor_log_input.py` so the example finding sets `"escape": False` without `"severity"` or `"miss_reason"`, and `"guards": {}`. `FIELD_NOTES` continues to document `escape`, `severity`, `miss_reason`, and `guards` for real escapes.

## Evidence

Hillclimb run `11da15ff8f47` found a lane that filled the template logged an accepted low nit with no change as a review escape twice (`dd31f417` #1613..#1651 and #1713), polluting the escape counts that drive reviewer rules. Queue item: `refactor-log-template-does-not-default-a-finding`.

## Result

Filling the `log --help` template for a non-escape finding writes only the finder row and zero `review_escape` rows; real escapes still log with `miss_reason`. Verified by `tests/scripts/test_refactor_flow.py::RefactorFlowTest::test_log_template_does_not_write_an_escape_row_by_default`.

## Watch

None.

## Back-out

Revert the `LOG_TEMPLATE` edit in `claude/.claude/skills/refactor/scripts/refactor_log_input.py` and its test in `tests/scripts/test_refactor_flow.py`.

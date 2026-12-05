---
type: "Change"
change_type: "fixed"
title: "Refactor log template defaults escape to false and refuses no-change escapes"
description: "Default LOG_TEMPLATE in refactor_log_input.py to escape: false (with empty guards) and refuse escape: true when actioned is neither fixed nor ask, so accepted no-change nits never log as review escapes."
generated: {"by": "antigravity/gemini", "at": "2026-12-05T08:51:38-06:00"}
seq: 1
kind: "fix"
components: ["skill/refactor", "script/refactor-log-input"]
evidence: ["transcript read"]
watches: []
test: "tests/scripts/test_refactor_flow.py::RefactorFlowTest::test_log_refuses_escape_true_when_finding_has_no_change"
queue: "refactor-log-template-does-not-default-a-finding"
---

## Change

- `claude/.claude/skills/refactor/scripts/refactor_log_input.py`:
  - Changed `LOG_TEMPLATE`'s sample finding from `"escape": True, "miss_reason": "overlooked"` to `"escape": False` (and `"guards": {}`).
  - Added a check in `validate_escape_finding` refusing `escape: true` unless `actioned` is `fixed` or `ask`.
- `tests/scripts/test_refactor_flow.py`: verified the default template writes 0 escape rows and added `test_log_refuses_escape_true_when_finding_has_no_change`.

## Evidence

- Hillclimb run `11da15ff8f47` (`dd31f417 #1613..#1651` and `#1713`): a lane filling `LOG_TEMPLATE` logged an accepted low nit with no change as a review escape twice because the template defaulted to `"escape": True`.

## Result

Filling `LOG_TEMPLATE` no longer logs an escape by default, no-change findings marked `escape: true` are refused, and real escapes still log with their `miss_reason`.

## Watch

None: covered by deterministic unit tests in `tests/scripts/test_refactor_flow.py`.

## Back-out

Revert `LOG_TEMPLATE` and the `actioned` guard in `claude/.claude/skills/refactor/scripts/refactor_log_input.py`.

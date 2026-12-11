---
type: "Change"
change_type: "fixed"
title: "Scripted plan verifier compiles its verdict schema in strict mode"
description: "The scripted criteria stage accepts integer and text line references without disabling strict schema checks."
generated: {"by": "process:pi", "at": "2026-12-10T00:03:29-06:00"}
seq: 1
kind: "fix"
components: ["agent/plan-verifier"]
evidence: ["session"]
watches: []
test: "tests/scripts/test_verifier_rows.py::CheckedRowsTest.test_a_line_that_names_a_test_keeps_the_row_at_line_zero"
---

## Change

Use separate schema alternatives for integer and string line references, preserving the existing row contract.

## Evidence

The serialized schema used by `review_driver.py --criteria` failed strict compilation on `rows.items.properties.line` under AJV 8.20.0.

## Result

AJV strict compilation passes; numeric lines, ranges, test names and omitted lines validate, while null, boolean, fractional and array lines fail. The existing verdict-row tests pass.

## Watch

-

## Back-out

Revert the verdict schema change.

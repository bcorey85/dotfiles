---
type: "Change"
change_type: "fixed"
title: "Validate live reviewer labels before sorting findings"
description: "The live review loop checks each reviewer’s labels together and stops without credit on a failed correction."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T09:08:55-06:00"}
seq: 3
kind: "fix"
components: ["agent/review-loop"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest.test_live_report_requires_a_corrected_grade_for_a_test_gap"
asked: "2026-12-12: The user selected issue 363 to finish finding label validation in the live review loop."
---

## Change

`claude/.claude/skills/_shared/review-loop.md` calls `claude/.claude/scripts/review/review_core.py` check-labels once per reviewer report with findings before merging duplicates or routing protected paths. The live and scripted loops share rule definition, level, class, routing and nit checks. Test gaps and weak assertions use the test pack or the mandatory-check exception. A reviewer gets one correction, then an unresolved error stops the live loop without credit.

## Evidence

The reported live workflow sorted findings without checking labels. CLI replay supplied a wrong level for core:M3, an absent rule, core:S2 on a test gap, three nits, and a nit beside a fix.

## Result

Each malformed report exited 1. The corrected core:M3 report and an ask with two nits exited 0. The CLI checks labels, not whether a model followed the retry instructions.

## Watch

-

## Back-out

Revert the live call and its validation command together.

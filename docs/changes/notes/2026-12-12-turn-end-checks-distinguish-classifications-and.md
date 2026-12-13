---
type: "Change"
change_type: "fixed"
title: "Turn-end checks distinguish classifications and respect glossary approval"
description: "The Stop hook lets a classification stand and lets the user decide whether to add a glossary term when the repo reserves that decision."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T22:48:17-06:00"}
seq: 59
kind: "fix"
components: ["script/turn-end-gate", "script/announced-step", "script/permission-question"]
evidence: ["session"]
watches: []
test: "tests/scripts/test_permission_question.py::PermissionQuestionOutwardTest.test_glossary_addition_waits_for_approval_only_where_reserved"
origin: "session-report"
queue: "515"
---

## Change

Rule 1 checks permission questions against the checkout's glossary approval rule. Rule 2 distinguishes classifications from promises to act. Block reasons carry the rule number.

## Evidence

Session reports and local Stop replays.

## Result

The glossary question passed in both checkouts that require approval and blocked in seven without that rule. A classification followed by a promise to rerun the suite still blocked. Median of 11 local runs: 73 ms for the existing Stop hook on the glossary question, 22 ms for bare Python.

## Watch

Count incorrect blocks by rule number in Stop reasons.

## Back-out

Revert the turn-end gate change and its regression test together.

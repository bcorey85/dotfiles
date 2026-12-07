---
type: "Change"
change_type: "changed"
title: "A ticket from GitHub issues is owned by the hitl label"
description: "A ticket whose Source lines are GitHub issues has the criteria owner user when any issue carries the hitl label, else session; with no criteria the owner is plan."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T22:41:34-06:00"}
seq: 45
kind: "fix"
components: ["script/plan-criteria"]
evidence: ["tests/scripts/test_plan_format.py"]
watches: []
test: "tests/scripts/test_plan_format.py::CriteriaOwnerTest::test_a_ticket_from_issues_is_user_owned_when_any_issue_carries_hitl_else_session"
---

## Change

`criteria_owner` reads `Source: <issue url> labels: a, b` lines. With criteria, the owner is `user` when any issue line lists `hitl`, else `session`. A ticket with no criteria heading is `plan`. When queue and issue Source lines both appear, `user` wins.

## Evidence

Tests: tests/scripts/test_plan_format.py::CriteriaOwnerTest.

## Result

`plan_check.py owner` names the user for a hitl issue ticket and the session for the rest.

## Watch

-

## Back-out

Revert the commit.

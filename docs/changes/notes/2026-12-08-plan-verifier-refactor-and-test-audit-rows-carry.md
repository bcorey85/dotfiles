---
type: "Change"
change_type: "changed"
title: "Plan-verifier, refactor and test-audit rows carry level and rule_id"
description: "Plan-verifier, refactor and test-audit finding rows carry level and rule_id when their agent grades one."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-08T07:27:09-06:00"}
seq: 4
kind: "fix"
components: ["script/verifier-rows", "agent/plan-verifier", "skill/test-audit", "skill/refactor"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_verifier_rows.py::LogRowsTest::test_a_gap_the_verifier_graded_logs_its_level_and_rule_id_and_an_ungraded_gap_logs_neither"
---

## Change

The plan-verifier reply schema takes optional `level` and `rule_id` on a row, and verifier_rows.py passes them to log-review-finding on a plan-drift finding row and to log-escape on a drift-gate escape row. The agent sets them only on a gap it grades by severity-core. The refactor finding-row template and the test-audit finding-row template gain optional `level` and `rule_id`. A row the agent does not grade carries neither. The markdown report path of the plan-verifier has no level column, so only a schema reply carries them.

## Evidence

user request: agent-evals #268, writer side.

## Result

Not measured on live rows.

## Watch

-

## Back-out

Revert the commit; those finding rows carry no level.

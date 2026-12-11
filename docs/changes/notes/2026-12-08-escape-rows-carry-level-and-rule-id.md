---
type: "Change"
change_type: "changed"
title: "Escape rows carry level and rule_id"
description: "log-escape takes level and rule_id on the severity-core ladder; escape callers pass level in place of severity."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-08T07:27:08-06:00"}
seq: 3
kind: "fix"
components: ["script/log-escape", "script/fix-loop-end", "skill/escape"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_log_escape.py::LogEscapeTest::test_level_and_rule_id_reach_the_row_and_a_ledger_that_refuses_them_gets_the_row_without_them"
---

## Change

log-escape accepts `level` (must-fix, should-fix or nit) and `rule_id`, checked by review_row_vocab.py as log-review-finding does; a value off the ladder is refused. The legacy `severity` field is still accepted, and old rows stay as they are. The /escape, /cc, /commit, /pr-comments, /fix, /close-branch and refactor row templates, fix_loop_end.py escape, and the prod_escape.py hint now ask for `level` and `rule_id`; the plan-review escape line asks for `level` only. A ledger build whose registry lacks the two fields refuses them; log-escape then sends the row without them, and both stay in the local escape-text file.

## Evidence

user request: agent-evals #268, writer side.

## Result

Not measured on live rows.

## Watch

-

## Back-out

Revert the commit; escape rows go back to `severity`.

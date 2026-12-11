---
type: "Change"
change_type: "fixed"
title: "Fix-commit churn counts fix wording anywhere in the subject"
description: "fix_churn counts a commit as a fix by the cost_audit classifier, which reads fix wording anywhere in the subject, so files with real fix churn reach the collapse threshold."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T20:12:55-06:00"}
seq: 9
kind: "fix"
components: ["script/concentration"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_concentration.py::ConcentrationGateTest.test_churn_counts_only_fix_commits_after_the_last_collapse_merge"
queue: "337"
---

## Change

`lib/fix_churn.py` `FIX_SUBJECT` is now the pattern from agent-evals `bin/cost_audit.py`: the verb fix or fixes anywhere in the subject, or bug, wrong, refuses, stops or false positive, minus only these noun uses of fix: after a, the, 's, review, "-" or "_", or before coder, pass, diff, induced, finding, only or churn. Any other noun use counts. The old pattern matched only a subject that starts with fix, fixes or fixed; a subject that says only "fixed" no longer counts, as in cost_audit. Every caller (concentration.py, review_loop_plan.py, merge_gate's collapse check, tao_scoreboard) gets it from this one module.

## Evidence

census

## Result

Files at 5 or more fix commits in 90 days since their last collapse: dotfiles scripts 0 to 6 (lane_status, shell_command, phase_start, fork_children, session_registry, human_turn_lookup), agent-evals bin 0 to 3.

## Watch

-

## Back-out

Revert the commit.

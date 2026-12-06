---
type: "Change"
change_type: "fixed"
title: "verify-log reads plan-verifier reports directly with --report"
description: "verify-log --report <file|-> parses the plan-verifier markdown report directly into verdict rows and collapses split labels (Ticket #1a/#1b) to the worse verdict."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-06T13:37:00-06:00"}
seq: 6
kind: "fix"
components: ["script/verify-log", "skill/close-branch"]
evidence: ["work-log"]
watches: []
test: "tests/scripts/test_verify_branch_script.py::ReportLogTest.test_report_logs_every_label_and_collapses_split_ticket_labels_to_worse_verdict"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
queue: ["verify-log-reads-the-plan-verifier-verdict-rows"]
---

## Change

Added `claude/.claude/scripts/lib/verifier_report.py` and wired `--report <file|->` into `claude/.claude/scripts/review/verify-log`. `verify-log --report` parses the `plan-verifier` markdown report (`### Verdicts` table, `### Acceptance criteria`, and `### Evidence` failed automated checks), extracts `file:line` references, and collapses split labels (such as `Ticket #1a` and `Ticket #1b`) into a single row carrying the worse verdict.

## Evidence

work-log

## Result

`tests/lint.sh` and `tests/scripts/test_verify_branch_script.py` pass. Removes the need for the main session to hand-convert verdict tables into JSON or manually merge split ticket labels.

## Watch

-

## Back-out

Revert the commit adding `lib/verifier_report.py` and `--report` in `review/verify-log`.

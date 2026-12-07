---
type: "Change"
change_type: "changed"
title: "One PlanFolder reader locates a plan's ticket and criteria file"
description: "verify-prep, plan_format, plan_criteria and coder_packet locate and read a plan folder's plan, ticket and acceptance-criteria.md through one lazy PlanFolder value; verify_common shares the no-ticket criteria rule through run_criteria_entries."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T19:41:57-06:00"}
seq: 32
kind: "fix"
components: ["script/plan-format", "script/verify-prep", "script/verify-log"]
evidence: ["census"]
watches: []
---

## Change

`lib/plan_criteria.py` gains `PlanFolder`, built from a plan file or folder, resolving plan, ticket and criteria file lazily and reading each once. `run_criteria_entries` holds the no-ticket criteria rule; verify_common's branch wrappers (used by verify-log) share it, and verify-log still reads the ticket and criteria file itself. verify-prep, plan_format's plan_ac_quotes, missing_criteria_failure and spec_ac_failures, plan_criteria_owner and coder_packet read through PlanFolder; each keeps its own error policy. `read_utf8` is the one UTF-8-checked file read. One behavior change: a non-UTF-8 ticket or criteria file raises PlanFormatError instead of UnicodeDecodeError, so verify-prep reports a VerifyError and `plan_check owner` prints the error instead of a traceback.

## Evidence

census: about 10 of the 30 fix commits on plan_format.py in 90 days came from callers locating these files on their own (agent-evals #114).

## Result

Suite 6579 passed, 0 failed; lint clean on changed files. No new test: a refactor meets no test bar.

## Watch

None: the only behavior change is the clearer non-UTF-8 error.

## Back-out

Revert the branch commit on collapse/plan-format.

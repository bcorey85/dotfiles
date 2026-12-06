---
type: "Change"
change_type: "fixed"
title: "plan_check enforces decision-log sign-off integrity and cited path:line spans"
description: "plan_check.py deterministically flags passive/unconfirmed user rulings, open decision-queue items on --final, criteria sign-offs dated after criteria edits, and invalid repo path:line citations."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-06T12:47:36-06:00"}
seq: 6
kind: "fix"
components: ["script/plan-check", "skill/eng-spec"]
evidence: ["work-log"]
watches: []
test: "tests/scripts/test_plan_check.py::PlanIntegrityCheckTest.test_unconfirmed_user_ruling_in_decision_log_fails_check"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
queue: ["eng-spec-logs-rulings-as-user-sign-offs-and-edits", "hand-back-claims-of-checks-the-agent-never-ran"]
---

## Change

Added `claude/.claude/scripts/lib/plan_integrity.py` and wired it into `claude/.claude/scripts/code/plan_check.py` (0 net lines added to `code/`). `plan_check.py check [--final] <plan>` now deterministically checks:

1. Passive-consent or unconfirmed user approval claims (`unopposed`, `no objection`, `by silence`, `pending user`, etc.) in `03-decisions.md` and `## Plan Deviations`.
2. Unresolved `- [ ]` decision-queue items in `03-decisions.md` when `--final` is passed.
3. Criteria sign-offs dated strictly after `acceptance-criteria.md`'s last modified date.
4. Backticked `path:line` / `path:start-end` citations against the repo tree (out-of-range line numbers, or missing files under an existing top-level repo directory).

## Evidence

work-log

## Result

64 tests in `test_plan_check.py` and `test_spec_ac_check.py` pass; `tests/lint.sh` passes cleanly. Sweeping 7 real plans under `~/dev/` flagged 1 genuine unconfirmed user ruling (`BV-EVAL-1/03-decisions.md:211`, `owner raised no objection`) and 0 false positives.

## Watch

-

## Back-out

Revert the commit adding `lib/plan_integrity.py` and its call in `code/plan_check.py`.

---
type: "Change"
change_type: "changed"
title: "The fixer and the ask ruler read a finding's plan_impact record"
description: "review_core.finding_text renders a finding as file:line title: detail plus its PLAN-IMPACT-RECORDS line; review_driver's fix brief and --rule-asks ruler prompt both use it, and the fix and fix_checks steps are one function."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T07:12:59-06:00"}
seq: 5
kind: "fix"
components: ["script/review-core", "script/review-driver"]
evidence: ["judgment"]
watches: []
test: ""
---

## Change

`review_core.finding_text` owns the one text form of a finding. When the finding carries `plan_impact`, the text adds the `PLAN-IMPACT-RECORDS:` line from `lib/plan_impact.py`. The fix coder's issue list and the ask ruler's bullets read it, replacing two copies of the format. `run_fix_checks_step` folds into `run_fix_step`. `scripts/CLAUDE.md` names `finding_text` as the owner (ruled by agent-evals-66, 2026-12-07).

## Evidence

agent-evals #165: only title and detail reached the fixer and the ruler.

## Result

Review tests pass. The escape row is not changed: it carries the caller's own one-line desc, not a finding's text.

## Watch

None.

## Back-out

Revert the commit.

---
type: "Change"
change_type: "changed"
title: "An unconfirmed-premise ask carries the defect's level"
description: "severity-core's premise line: a reviewer that cannot confirm a premise emits ask with the level the defect would get if real, not ask without a level."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T21:31:42-06:00"}
seq: 33
kind: "user-rule"
components: ["skill/severity-core"]
evidence: ["judgment"]
watches: []
test: ""
asked: "2026-12-07: finding rows log the severity-core level and rule id (agent-evals #267); agent-evals-cc ruled the same day that an ask carries its defect's level and that this line is a procedure rule proven by one real run"
proof: []
unmeasured: "Procedure rule: no rule-meter run. The merge gate's rule-meter check reads only on/off counts or kind fix, so it cannot read this note's proof run."
---

## Change

severity-core.md's premise line now says a reviewer that cannot confirm a premise emits `ask` with the level the defect would get if real. The Consumer mapping names review_core's `level` beside `severity`.

## Evidence

Procedure rule under METHOD § Rule-meter runs: it names an output field the model cannot guess, so its proof is one real run whose output shows the step.

## Result

The /close-branch review of feat/finding-rows-log-severity-level (2026-12-08 03:12-03:22Z, lane verify, scope branch-exit) wrote two ask rows to `~/.claude/review-findings.jsonl` that carry a level: `disposition=ask level=should-fix rule_id=core:S2` and `disposition=ask level=should-fix rule_id=smell:S2`.

The merge gate cleared this note through its any-note pass (the lane's kind-fix note), not through this note's own evidence; the gate bug is queued.

## Watch

-

## Back-out

Revert the severity-core.md line; an ask goes back to carrying no level.

---
type: "Change"
change_type: "changed"
title: "Eng-spec asks whether full ticket scope warrants the cost"
description: "Put an unexpectedly costly full ticket or disproportionate requirement first in the existing decision walk before committing to the work."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-13T14:10:07-06:00"}
seq: 10
origin: "user"
kind: "user-rule"
components: ["skill/eng-spec"]
evidence: ["user preference", "procedure run"]
watches: []
asked: "2026-12-13: The user requested a prominent decision on disproportionate or unexpectedly large in-scope work before implementation, with costs, alternatives and an opportunity to challenge the criteria."
proof: ["2026-12-13 manual decision walk with Phase 5 blob b152a442f, Phase 6 ac98057f1 and review 9069ee9bc. A historical worker change and synthetic replies yielded a leading D2 warning, D1 routine decision. Reopening the ledger after batch acceptance showed 1/2 resolved, D2 still open. A single optional registry field with existing patterns yielded no warning. Not a native Claude trial."]
unmeasured: "The meter cannot decide which investment this ticket owner considers worthwhile or what cost surprises them. The manual exercise checks the decision procedure, not warning selection, planning quality or model compliance."
queue: "530"
---

## Change

`claude/.claude/skills/eng-spec/phases/5-decisions.md` puts the cost decision first in the existing ledger walk. `claude/.claude/skills/eng-spec/phases/6-finalize.md` covers the complete design even on a skipped walk, and new costs before owner decisions or review. `claude/.claude/skills/eng-spec/phases/6b-review.md` routes new costs from findings and repairs before another ruling, dispatch or finalization.

## Evidence

An explicit owner ruling and a manual walkthrough. The existing gate covers specified additions outside the ticket. It did not require a decision on the combined cost of requirements already inside it.

## Result

The walkthrough compared keeping latency and CPU goals with deferring the latter. It named the work that would remain and the conditional saving in worker coordination. A newly discovered lock cost updated the pending item instead of opening a duplicate. No scope reduction was assumed. An unattended walk returns the outstanding decision rather than accepting it. This is an instruction, not script enforcement.

## Watch

None. A missed high-cost trade-off or an unnecessary repeated warning in a real decision walk warrants revisiting the procedure.

## Back-out

Remove the scope warning and its two late entry points. Preserve the existing scope gate and explicit approvals.

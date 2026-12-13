---
type: "Change"
change_type: "fixed"
title: "Preserve material test expectation changes in the phase handback"
description: "The phase summary tells the user which test guarantee changed and why."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-13T08:43:34-06:00"}
seq: 2
origin: "user"
kind: "user-rule"
components: ["skill/code"]
evidence: ["user rule", "saved handback"]
watches: []
asked: "2026-12-13: Carry material expectation changes and their authority into the existing handback without fixture noise."
queue: "561"
---

## Change

Review-loop state retains expectation WHY notes from implementation and later fixes across resume. The coder summary uses them and the phase diff to show the old and new guarantee, reason and authority outside the capped behavior delta. Routine setup and reverted changes stay out. Missing test authority blocks completion and stays in the existing asks list. A settled answer that needs an edit gets one automatic correction pass and another review. Plan-impact routing also runs before a no-plan completion STOP.

## Evidence

User rule and saved handback. A coder reported dropping an empty-stderr assertion during a writer migration. The phase summary reported fixture changes without naming the lost check.

## Result

Unmeasured handback candidate. The saved handback is evidence of the original loss, not a run of this text. The prior draft's smoke arms returned no summaries; there is no behavioral result for this candidate.

## Watch

No intake metric links an individual expectation change to its wording in the phase handback.

## Back-out

Revert the handback commit and its anchor updates independently of the coder-core wording.

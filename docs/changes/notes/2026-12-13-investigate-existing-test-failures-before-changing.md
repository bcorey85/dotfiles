---
type: "Change"
change_type: "fixed"
title: "Investigate existing test failures before changing expectations"
description: "The coder checks intended behavior before changing an existing test and names the authority for material changes."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-13T08:43:22-06:00"}
seq: 1
origin: "user"
kind: "user-rule"
components: ["skill/coder-core"]
evidence: ["user rule", "saved handback", "local gate replay"]
watches: []
asked: "2026-12-13: Investigate failing tests without interrupting routine repairs and explain material expectation changes."
queue: "561"
---

## Change

The coder fixes production regressions and preserves assertions when adapting setup. A changed expectation needs a superseding ticket requirement or approved decision. Unresolved choices stay open. The existing WHY line carries the old and new guarantee, reason and authority. The compact candidate shortens existing directives in place to meet the coder-core cap.

## Evidence

User rule, saved handback and local gate replay.

## Result

Unmeasured compact candidate. The saved handback and gate replay predate this wording. On the prior draft, the gate accepted both a corrected calculation and an expectation changed to match the output; smoke arms timed out without decisions. Neither is behavioral evidence for this candidate.

## Watch

No intake metric distinguishes a justified expectation change from matching the implementation.

## Back-out

Revert the compact coder variant and its anchors; use a cap-compliant baseline if removing the #561 behavior.

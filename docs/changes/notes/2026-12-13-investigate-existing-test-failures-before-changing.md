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

The coder fixes production regressions and preserves assertions when adapting setup. A changed expectation needs a superseding requirement or decision. Unresolved choices stay open. The existing WHY line carries material changes and their authority.

## Evidence

User rule, saved handback and local gate replay.

## Result

Candidate only. The gate accepted both a corrected calculation and an expectation changed to match the output. That comparison does not show a model effect. Both smoke arms hit the five-hour limit before returning decisions.

## Watch

No intake metric distinguishes a justified expectation change from matching the implementation.

## Back-out

Remove the existing-test decision block from Verify before you report and refresh its anchor.

---
type: "Change"
change_type: "fixed"
title: "Report changed test guarantees without fixture notes"
description: "A test expectation change gets a WHY at its assertion; fixture-only edits do not."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-13T12:22:52-06:00"}
seq: 3
origin: "user"
kind: "user-rule"
components: ["skill/coder-core"]
evidence: ["user rule", "saved handbacks"]
watches: []
asked: "2026-12-13: Keep trying to retain material test changes and their authority without setup noise."
queue: "561"
---

## Change

Test only the existing WHY handback. Replace the earlier draft decision block and its reporting sentence with one instruction at the handoff. Both arms retain the same surrounding wording. Neither arm changes the gate or the phase summary.

## Evidence

User rule and saved handbacks. Every extracted note that described the changed expectation came with an extra note about fixture setup.

## Result

Candidate only. A clean coder report does not prove that the final summary preserves it.

## Watch

The intake has no field comparing the assertion with the reported transition and authority.

## Back-out

Remove the test-specific line under WHY and refresh the handoff anchor.

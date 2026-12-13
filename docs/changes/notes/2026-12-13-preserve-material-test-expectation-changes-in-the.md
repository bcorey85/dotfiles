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

The behavior delta retains the previous and current guarantee and the decision behind a material test change. Routine setup stays out. Unclear authority belongs in the existing questions list.

## Evidence

User rule and saved handback. A coder reported dropping an empty-stderr assertion during a writer migration. The phase summary reported fixture changes without naming the lost check.

## Result

Candidate only. The two smoke arms hit the five-hour limit before returning summaries. No behavioral result yet.

## Watch

No intake metric links an individual expectation change to its wording in the phase handback.

## Back-out

Remove the expectation guidance from the phase-complete block and refresh its anchor.

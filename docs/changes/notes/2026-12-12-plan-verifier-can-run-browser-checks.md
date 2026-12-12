---
type: "Change"
change_type: "changed"
title: "Plan verifier can run browser checks"
description: "The plan verifier can run browser checks from the terminal instead of leaving every UI check to a person."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T14:47:11-06:00"}
seq: 41
kind: "user-rule"
components: ["agent/plan-verifier"]
evidence: ["user rule"]
watches: []
asked: "2026-12-12: Allow the verifier to drive a browser for manual checks it can execute."
unmeasured: "The rule meter does not exercise a browser and capture a UI result. The local check exercised Chromium, not an agent dispatch."
---

## Change

`claude/.claude/agents/plan-verifier.md` and `opencode/.config/opencode/agents/plan-verifier.md` no longer classify all browser interactions as human-only. The verifier can use a browser from the terminal with its existing tools.

## Evidence

User rule. A local headless Chromium run clicked a Save button on a self-contained page and returned the changed button text, Saved.

## Result

The verifier still needs the command and observed output to check off an item. An interaction it cannot drive or document stays on the human checklist. Tool permissions and write scope are unchanged.

## Watch

No automatic browser launch or new dependency. No measured change in human checks.

## Back-out

Restore the browser exclusion in both Manual Verification sections and restore the matching rule anchor.

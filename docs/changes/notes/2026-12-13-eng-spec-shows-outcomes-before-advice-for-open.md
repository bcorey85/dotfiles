---
type: "Change"
change_type: "changed"
title: "Eng-spec shows outcomes before advice for open intent decisions"
description: "Phase 5 shows the open count and dependencies; use concrete outcomes before advice for interactive items that already need the user's intent."
generated: {"by": "pi/gpt-6.2-sol", "at": "2026-12-13T10:19:48-06:00"}
seq: 4
origin: "user"
kind: "procedure-rule"
components: ["skill/eng-spec"]
evidence: ["user preference", "procedure run"]
proof: ["2026-12-13 manual Phase 5 run at 9439bb2a5 with a synthetic five-item queue: a drill-down on the spend comparison showed trade-offs without a recommendation. After an explicit outcome, deferral and batch acceptance, reopening 03-decisions.md showed 3/5 resolved. Only link order was batch accepted; the conditional item was inapplicable, TSV approval and deferred ID format remained open. Not a native Claude trial."]
watches: []
asked: "2026-12-13: The user chose a numbered decision walk with concrete outcomes and conditional follow-ups visible before advice, then asked to implement that format."
unmeasured: "The meter cannot grade whether the user prefers the interaction or recognizes their intent from it. The historical comparison was a preference ruling, not a live trial."
queue: "537"
---

## Change

`claude/.claude/skills/eng-spec/phases/5-decisions.md` changes how the existing queue is presented and recorded.

Phase 5 keeps the full decision list and saves dependencies and deferrals in the ledger so a fresh session can resume. For an interactive item that already needs the user's intended outcome, contrast outcomes and keep any requested drill-down neutral until the user answers or explicitly delegates. Routine and headless items remain recommendation-first; unattended runs return blockers via the existing report-to route when present, rather than waiting for a user reply. Only recommendations actually accepted in the batch are logged that way; neutral, deferred, and inapplicable items are not batch acceptances.

## Evidence

User preference in the [historical planning comparison](https://github.com/bcorey85/agent-evals/issues/537), followed by explicit implementation authorization. The historical ticket's decision stands.

## Result

The format uses the existing decision walk and ledger; it changes neither which decisions require the user's own call nor explicit approvals, research order, or the pre-finalization completeness requirement. No broader ask-selection or interruption rule shipped.

## Watch

None. Not measured in a live decision walk.

## Back-out

Restore Phase 5's prior decision-list format.

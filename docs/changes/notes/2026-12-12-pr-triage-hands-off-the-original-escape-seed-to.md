---
type: "Change"
change_type: "fixed"
title: "PR triage hands off the original escape seed to the fix loop"
description: "PR triage and review findings use one seed, with explicit report flags and the correct source id."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T10:51:33-06:00"}
seq: 10
kind: "procedure-rule"
components: ["skill/review-findings", "skill/pr-comments"]
evidence: ["reproduction"]
watches: []
proof: ["Scratch seed and escape commands run on 2026-12-12 logged the bot inline comment and human review body under different stages despite matching numeric ids, and skipped the false item. The PR triage/fix command test verified that a shared seed updates the original pre-credit identity."]
---

## Change

Use a boolean on every item and only the source id for its PR entry type. Seed in the reviewed checkout and copy an existing triage seed unchanged into the loop. For a newly reported defect on resume, update and seed before logging. Retract only live escapes.

## Evidence

Scratch seed and escape commands run on 2026-12-12 logged the bot inline comment and human review body under different stages despite matching numeric ids, and skipped the false item. The PR triage/fix command test verified that a shared seed updates the original pre-credit identity.

## Result

PR triage and review findings use one seed, with explicit report flags and the correct source id.

## Watch

-

## Back-out

Revert the changed paths together.

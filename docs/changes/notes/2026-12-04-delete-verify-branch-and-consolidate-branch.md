---
type: "Change"
change_type: "removed"
title: "Delete verify-branch and consolidate branch closing into close-branch"
description: "Deletes the duplicate verify-branch skill and folds its referenced exit-code, logging, and Jira-refetch blocks into close-branch so every branch exit runs one canonical skill."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-04T12:17:39-06:00"}
seq: 2
kind: "user-rule"
components: ["skill/verify-branch", "skill/close-branch", "rule/orchestration", "shared/lane-brief", "agent/plan-verifier"]
evidence: ["bench run", "census", "user rule"]
watches: []
test: ""
asked: "2026-12-04: user asked to delete verify-branch and consolidate branch closing into close-branch"
proof: []
unmeasured: "Work logs track close-branch vs verify-branch invocations; script-side references under claude/.claude/scripts remain gated by the write-edit hook until applied separately."
---

## Change

Deleted `skills/verify-branch/SKILL.md`. Folded the three blocks `skills/close-branch/SKILL.md` previously imported by reference from `verify-branch` (the Jira `## Comments` refetch and `verify-prep` exit-code table in Step 1, the `verify-log review` JSON row shape and `verify-log --rows` verdict/routing contract in Step 5) directly into `close-branch/SKILL.md`. Repointed `/verify-branch` skill references to `/close-branch` in `orchestration.md`, `skills/_shared/lane-brief.md`, `agents/plan-verifier.md`, `skills/code/SKILL.md`, `skills/escape/SKILL.md`, `skills/audit/review.md`, `skills/_shared/plan-format.md`, `skills/_shared/closing-phases.md`, `skills/_shared/escape-ratchet.md`, and `skills/_shared/nvim-jump.md`.

## Evidence

The single-pass close skill already replaced the multi-pass closing sequence at lower token cost and wall clock, yet work-log skill counts still showed 17 verify-branch calls against 3 close-branch calls over 30 days because `orchestration.md` and `lane-brief.md` still named `/verify-branch`. User asked to delete `verify-branch` on 2026-12-04.

## Result

One canonical branch-closing skill (`close-branch`) with no external references to a missing `verify-branch/SKILL.md`; guidance and prose-fact tests and `rule-anchors.sh check` pass.

## Watch

None: see unmeasured.

## Back-out

Restore `skills/verify-branch/SKILL.md` from git and revert the caller references.

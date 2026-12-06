---
type: "Change"
change_type: "changed"
title: "One architect agent designs any stack, replacing backend and frontend pair"
description: "Merge backend-architect and frontend-architect into a single architect agent holding both plan templates and update eng-spec phases 3, 4, and 6 and architect-core."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T14:45:44-06:00"}
seq: 8
kind: "user-rule"
components: ["agent/architect", "agent/backend-architect", "agent/frontend-architect", "skill/architect-core", "skill/eng-spec"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-12-04: merge the backend-architect and frontend-architect agents into a single architect agent"
proof: []
unmeasured: "Backend and frontend fixture completeness meter runs pending Opus rate window reset (2026-12-06T23:00Z)."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- Added `claude/.claude/agents/architect.md` combining the backend and frontend plan templates (`Data Models` / `API Endpoints` and `Component Hierarchy` / `State & Data Flow`), generalized pattern-consistency reuse rules, and stack edge cases on top of `architect-core`.
- Deleted `claude/.claude/agents/backend-architect.md` and `claude/.claude/agents/frontend-architect.md`.
- Updated `claude/.claude/skills/architect-core/SKILL.md`, `claude/.claude/skills/eng-spec/phases/3-scope.md`, `4-explore.md`, `6-finalize.md`, and `claude/.claude/README.md` to dispatch the single `architect` agent for backend, frontend, and fullstack scopes without a two-architect fullstack handoff.
- Updated `docs/rule-anchors.md` to replace the split architect rows with `agents/architect.md` and refresh the two `skills/architect-core/SKILL.md` hashes.

## Evidence

User direction on 2026-12-04 to collapse the two Opus architect agents into one stack-agnostic agent, matching the single-`coder` precedent. Both previous agents shared `model: opus`, identical read-only tools, and `architect-core`.

## Result

Removes one agent definition from the per-session agent listing and eliminates the fullstack two-architect exploration/finalization double dispatch in `/eng-spec`. Fixture completeness verification runs after the Opus window resets.

## Watch

None (user rule; follow up with fixture completeness check on backend and frontend tasks).

## Back-out

Revert the commit on `refactor/single-architect` to restore `backend-architect.md`, `frontend-architect.md`, and the two-architect `/eng-spec` phase prompts.

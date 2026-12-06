---
type: "Change"
change_type: "changed"
title: "Align test-intent, criteria, mutation-tester, cull-all and test-reviewer handback rules"
description: "Applies the likely-and-costly test bar to test-intent-reviewer Step 5 and non-ticket criteria, adds assertion-vs-crash failure kind to mutation-tester, refuses shared-helper survivors in cull-all Step 3, and adds the SubagentHandback send step to test-reviewer."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T15:10:19-06:00"}
seq: 8
kind: "structured"
components: ["agent/test-intent-reviewer", "agent/mutation-tester", "skill/test-audit", "agent/test-reviewer", "agent/spec-criteria", "agent/plan-verifier", "skill/coder-core", "shared/plan-format"]
evidence: ["rule meter"]
watches: []
proof: ["2026-12-06-test-intent-criteria-mutation-tester-and-cull-all"]
unmeasured: "The test-reviewer SubagentHandback send line cannot be graded in headless rule_meter runs because SubagentHandback is only provided to subagents."
---

## Change

- `agents/test-intent-reviewer.md`: applies the likely-and-costly bar to Step 5 weak assertions and unpinned (`absent`) plan promises, and tightens Step 6 `CULL-COVERED` to require the survivor to enter the same entry point (not only a shared downstream helper).
- `agents/spec-criteria.md`, `skills/coder-core/SKILL.md`, `skills/_shared/plan-format.md`, `agents/plan-verifier.md`, `agents/test-reviewer.md`: separates non-ticket additions under `## Damage-path additions` in `acceptance-criteria.md`, keeps ticket acceptance criteria always tested, and subjects non-ticket criteria to the likely-and-costly bar (`bar-exempt` in `plan-verifier`; concise wording in `coder-core` to stay within size-cap).
- `agents/mutation-tester.md`: requires `KILLED` verdicts and the `### Evidence` block to state whether each failing test failed on an `assertion` or a `crash`.
- `skills/test-audit/SKILL.md`: requires Cull-all Step 3 to check that the survivor enters the same entry point (function, caller/wrapper, and filter path) as the cut test before mutating, refusing shared-helper-only survivors.
- `agents/test-reviewer.md`: tells the agent to deliver its report in one `SubagentHandback` call when that tool is available.

## Evidence

rule meter

## Result

Four metered rules passed 8/arm at competing level (29/32 on vs 0/32 off overall); the `test-reviewer` handback line is unmeasured in headless runs and awaits user sign-off before landing.

## Watch

Watch for any test-gap escape on minor unpinned promises, any ticket criterion marked `bar-exempt`, or any `test-reviewer` handback rejection in work logs.

## Back-out

Revert the commit on `fix/test-reviewer-criteria-mutation-batch`.

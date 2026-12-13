---
type: "Change"
change_type: "changed"
title: "Plan behavior and distinguishing checks instead of incidental code"
description: "Specify what each change and check must accomplish without prescribing interchangeable code or a second test harness."
generated: {"by": "openai-codex/gpt-6.3-astra", "at": "2026-12-13T14:42:53-06:00"}
seq: 11
origin: "user"
kind: "user-rule"
components: ["skill/eng-spec", "agent/plan-reviewer"]
evidence: ["user preference", "procedure run"]
watches: []
asked: "2026-12-13: The user requested less prescriptive planning and proportionate verification, retaining checks that protect meaningful behavior without incidental assertions or testing machinery for its own sake."
proof: ["2026-12-13 manual Phase 6 walkthrough on an isolated timing-harness example: a shell-text test rejected quoted zero and missed a later override. The existing executable stub observed zero for both equivalent spellings and 20000 for the override. The revised one-slice plan named the child environment, existing fixture, file and command, not the spelling. plan_check.py check --final exited zero. This was not a native agent run."]
unmeasured: "The existing meter can count test names or read one pinned prompt without tools, not grade the evidence in a plan produced across the live planning workflow against both a harmless rewrite and a regression. No model-effect or cost claim."
---

## Change

`claude/.claude/agents/plan-reviewer.md` and `opencode/.config/opencode/agents/plan-reviewer.md` ask what differs between readings and which example defeats a proposed check. A check can protect retained behavior even when it already passes. An unchanged passing check cannot demonstrate a new behavior.

`claude/.claude/skills/eng-spec/phases/6-finalize.md` requests a full plan without freezing interchangeable details. The existing testability pass checks whether the proposed evidence distinguishes regressions from equivalent rewrites. `claude/.claude/skills/_shared/plan-format.md` replaces a general request for code blocks with changes, callers and contracts. It names existing coverage or the observable gap and file to change. Exact requirements, cross-phase coordination, required tests and real verification commands remain binding.

## Evidence

Owner preference and a manual plan walkthrough. The problem was the specification of the test, not a failure to implement what was requested. Diagnostic text can still be a contract, for instance when another command consumes it.

## Result

A timing script can satisfy the original text check while giving its child the wrong setting. Observing the child through the existing fixture catches that difference without another harness. The structural checker accepts the plan; it does not evaluate test quality. No coverage exemption, test removal or change to downstream review authority.

The real criteria dry run returned `CHECK 1.1 GREEN` and exit 1 before the proposed assertion. The existing test already checks seeded counts and timings, not the child setting. Keep those assertions; require the additional observation for the new guarantee. Passing the old suite is not proof of that guarantee.

Condensing Phase 6 also restores both planning budgets without changing the hook or the scope warning. On the previous tree, adding one word to the shared format was denied at 1,526 resident words. The hook now allows it at 1,391 resident and 8,636 total before the edit. It still denies growth to 1,501 resident or 8,701 total.

## Watch

None. Revisit if a planner leaves an interface unresolved, omits mandated coverage, or still pins incidental syntax when a behavioral check exists.

## Back-out

Restore the earlier Changes Required template, testability instructions and both reviewer prompts without restoring the excess phase length.

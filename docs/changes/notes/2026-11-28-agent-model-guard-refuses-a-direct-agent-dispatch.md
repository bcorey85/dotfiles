---
type: "Change"
change_type: "changed"
title: "agent-model-guard refuses a direct Agent dispatch of code-fork"
description: "agent-model-guard denies an Agent call with subagent_type code-fork, with or without a model, and names the Skill tool call to make instead."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T10:24:37-06:00"}
seq: 1
kind: "fix"
components: ["script/agent-model-guard"]
evidence: ["transcript"]
watches: []
test: "tests/scripts/test_agent_model_guard.py::AgentModelGuardTest::test_direct_code_fork_dispatch_is_denied_even_with_a_model"
asked: ""
proof: []
unmeasured: "A deterministic hook deny; no rule-meter fixture applies. The test pins the deny for an empty, a sonnet, an opus and an inherit model."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`claude/.claude/scripts/agent-model-guard.sh` denies `subagent_type: "code-fork"` before the model checks. The reason tells the caller to call the Skill tool with `code`, `review` or `fix` and pass the rest of the prompt as args.

## Evidence

Queue item "code-fork hands back before its nested review fork finishes". In the review-loop-nov23 session, main dispatched `Agent(code-fork)` directly 8 times. Two of those forks read the slash command as text, called Skill `review` or `code`, got a background fork launch and handed back with nothing to wait on. The skills fork through the Skill tool, which fires no Agent hook, so the deny never touches a skill start.

## Result

The new test passes on the fix and fails 4 subtests on the base script.

## Watch

The work machine's CB Security Hooks package supplies its own agent-model-guard.sh, so it needs the same code-fork deny.

## Back-out

Revert this commit alone; the guard's other checks are unchanged.

---
type: "Change"
change_type: "removed"
title: "Drop unused hooks, delete stale_citation_gate, and make usage loggers async"
description: "Removed 23 unused hooks from settings.json, deleted stale_citation_gate.py, and marked agent and skill usage loggers async."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-13T10:52:08-06:00"}
seq: 6
origin: "user"
kind: "user-rule"
components: ["script/stale-citation-gate", "script/log-agent-usage", "script/log-skill-use"]
evidence: ["user-rule"]
watches: []
asked: "2026-12-13: Audit settings.json hooks, drop unused Orca, Notification, AskUserQuestion, style-echo, and stale-citation hooks, delete stale_citation_gate.py, and make pure usage loggers async."
---

## Change

Removed 16 leftover Orca hooks, 3 Notification hooks, 2 denied AskUserQuestion hooks, the UserPromptSubmit style echo, and stale_citation_gate.py from claude/.claude/settings.json (65 to 42 hooks across 8 events). Deleted claude/.claude/scripts/gates/stale_citation_gate.py and its tests, removed it from code-vocabulary.md, and set async: true on log_agent_usage.py and both log_skill_usage.py hooks.

## Evidence

user-rule

## Result

Hooks drop from 65 to 42 across 8 events, stale_citation_gate.py is retired, and agent/skill telemetry no longer blocks tool or prompt execution.

## Watch

-

## Back-out

Restore the removed settings.json entries and stale_citation_gate.py from git history.

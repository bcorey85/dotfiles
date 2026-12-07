---
type: "Change"
change_type: "removed"
title: "Cut unused ledger MCP server and synchronous ledger-hook entries"
description: "Remove scripts/mcp_ledger, claude/.claude/scripts/telemetry/ledger-hook, all 9 ledger-hook entries from settings.json, and mcp__ledger__search from hillclimb/SKILL.md."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T15:25:19-06:00"}
seq: 10
kind: "user-rule"
components: ["script/ledger-hook", "script/mcp-ledger", "skill/hillclimb"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-12-06: remove the unused ledger MCP server registration and all synchronous ledger-hook entries from settings.json"
proof: []
unmeasured: "Per-session latency and token drop from removing 9 synchronous ledger-hook entries and always-loaded MCP server instructions."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- Removed `scripts/mcp_ledger`, `tests/scripts/test_mcp_ledger.py`, `claude/.claude/scripts/telemetry/ledger-hook`, `claude/.claude/scripts/telemetry/hook_local_row.py`, and `tests/scripts/test_ledger_hook.py`.
- Removed all 9 `ledger-hook` entries from `claude/.claude/settings.json` (`skill-use` ×2, `test-edit`, `session-start`, `doctor`, `session-end`, `subagent-stop`, `stop`, `stop-failure`).
- Removed `mcp__ledger__search` from `claude/.claude/skills/hillclimb/SKILL.md`, removed the `mcp_ledger` paragraph from `README.md`, and updated `tests/scripts/test_mcp_server_names.py` so `mcp__ledger__*` is no longer registered.

## Evidence

Work-log audit showed `mcp__ledger__*` called in 1 non-ledger work session out of 4,592 (15% failure rate in toolkit sessions), `ledger-hook test-edit` firing 97,098 times (~63–82 ms each) to speak once, and `ledger-hook doctor` injecting 2,371 warnings across 7,675 session starts. User approved removing both on 2026-12-06.

## Result

Eliminates always-loaded `ledger` MCP server instructions/tool schemas and ~152,000 synchronous `ledger-hook` invocations across live sessions while leaving the standalone `ledger` binary and data store untouched.

## Watch

None (removal approved by user).

## Back-out

Revert the commit on `cut/ledger-mcp-and-hooks` and rerun `./scripts/mcp_ledger` to restore the MCP registration and hooks.

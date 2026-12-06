---
type: "Change"
change_type: "removed"
title: "Delete the old review loop modules, tests, and dead gate imports"
description: "Deletes 63 unreachable old-loop modules (61 under review/, code_review_start.py, waiting_review_launch.py) and their 35 test files, and updates surviving callers and gates."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T17:01:00-06:00"}
seq: 19
kind: "user-rule"
components: ["script/review-core", "script/code-wait", "script/code-relay", "script/git-discipline-gate", "script/fork-write-scope"]
evidence: ["user ruling"]
watches: []
asked: "2026-12-06: delete the old review loop once /code and /fix move onto review_driver.py."
---

## Change

- Deleted 61 unreachable modules under `claude/.claude/scripts/review/`, `claude/.claude/scripts/code/code_review_start.py`, and `claude/.claude/scripts/gates/waiting_review_launch.py` (found by AST import-graph walk), along with 35 test files that tested only deleted code.
- Trimmed `claude/.claude/scripts/review/review_loop_prompts.py` to only the helpers `review_driver.py` uses.
- Trimmed `claude/.claude/scripts/code/code_wait.py` to the `agent` verb and shared run-folder helpers (removing its `review` verb and all `review/` imports).
- Updated `claude/.claude/scripts/code/code_relay.py` to check `reviewed_tree` and `<run folder>/review-result.json` instead of `handback.py`.
- Updated `claude/.claude/scripts/code/resume_review_gate.py` and `claude/.claude/scripts/gates/fork_write_scope.py` to recognize `review-core-state.json` and drop `review-fix` pending-launch checks.
- Updated `claude/.claude/scripts/gates/git_discipline_gate.py` to drop the lazy `push_asks` check (unresolved asks in `review_core` earn no reviewed-tree credit).
- Updated `claude/.claude/scripts/lib/fork_review.py` to recognize `review_driver.py` as a completed phase review.
- Updated `claude/.claude/scripts/tools/capture_packets.py` to keep `tree` mode (`coder_report`) and drop `store` mode (`handback`).
- Deleted `claude/.claude/scripts/lib/review_fix_names.py`, which nothing read once `review_fix*` was gone.
- `claude/.claude/settings.json`: removed the `PostToolUse` Agent hook `handback.py hook ran`, the `PreToolUse` Agent hook `handback.py hook dispatch`, the `handback.py hook handback` entry under `SubagentHandback`, and the `SessionStart` `resume|compact` hook `waiting_review_launch.py`. Each called a deleted script.
- Updated `claude/.claude/scripts/CLAUDE.md`, `docs/glossary.md`, and `docs/rule-anchors.md` to remove references to deleted files.

## Evidence

AST import-graph walk from `review_core.py`, `review_driver.py`, all skills, agents, gates, and tools.

## Result

Not measured on live sessions yet.

## Watch

None.

## Back-out

Revert the `feat/review-core-everywhere` branch.

---
type: "Change"
change_type: "added"
title: "A commit that deletes a still-called script is refused"
description: "callers.py lists every reference to a script across agent-evals, dotfiles and agent-ledger-dev; the pre-commit hook refuses a deletion while a live caller remains."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T23:12:24-06:00"}
seq: 42
kind: "user-rule"
components: ["script/callers", "script/pre-commit"]
evidence: ["user rule"]
watches: []
asked: "2026-12-06: scripts were deleted and re-added several times, so one callers command decides if a script is dead and a commit that deletes a still-called script is refused"
---

## Change

`tools/callers.py <path-or-name>` lists each reference to a script, with file:line, across the three toolkit repos: hidden folders, tests, settings hooks, workflows, imports, and both spellings of the stem. It marks each hit live or removable-with-it (the script itself, or a test named for it that imports no other script beside it). `callers.py --staged` checks every script the staged commit deletes, and `.githooks/pre-commit` runs it, fail-closed. The script-rules doc points its caller search at the command, and scripts/CLAUDE.md names it as the owner.

## Evidence

user rule

## Result

On stop_idle_orchestrator, sweep_pairs and evidence_repos it names test_stop_idle_orchestrator.py, test_scrub_readers.py:115,120 and test_evidence_repos.py, which a hand search missed. A commit deleting bin/sweep_pairs.py alone is refused.

## Watch

-

## Back-out

Drop the callers line from dotfiles' .githooks/pre-commit and delete agent-evals' .githooks/pre-commit, which calls ~/.claude/scripts/tools/callers.py and fails closed when it is missing.

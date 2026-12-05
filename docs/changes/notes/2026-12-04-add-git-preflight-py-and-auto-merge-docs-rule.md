---
type: "Change"
change_type: "added"
title: "Add git_preflight.py and auto-merge docs/rule-anchors.md"
description: "Add read-only git_preflight.py to verify patches, pre-commit hooks, remote conflicts, and trunk branch before user-facing git commands, and register docs/rule-anchors.md for the built-page merge driver."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-04T22:50:56-06:00"}
seq: 19
kind: "fix"
components: ["rule/claude-md"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_git_preflight.py::GitPreflightTest.test_push_conflict_dry_run_catches_remote_conflict_without_mutating_tree"
---

## Change

Added `claude/.claude/scripts/tools/git_preflight.py` (with unit tests in `tests/scripts/test_git_preflight.py`) to mechanically verify `--patch`, `--commit`, `--push`, and `--no-direct-trunk` before handing the user a git command, updated `CLAUDE.md` Safety Rails to require running it, and added `docs/rule-anchors.md merge=built-page` to `.gitattributes`.

## Evidence

census

## Result

Corrupt patches, missing change notes, stale rule-anchor hashes, direct-on-trunk edits, and remote rebase conflicts are caught before a command reaches the user.

## Watch

-

## Back-out

-

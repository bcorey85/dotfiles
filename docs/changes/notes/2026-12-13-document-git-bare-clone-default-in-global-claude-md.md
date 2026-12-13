---
type: "Change"
change_type: "changed"
title: "Document git-bare-clone default in global CLAUDE.md"
description: "Add a one-line rule in claude/.claude/CLAUDE.md directing agents to clone new repos with git-bare-clone and place manual worktrees inside <dir>/<name>."
generated: {"by": "antigravity/gemini-3", "at": "2026-12-13T14:50:00-06:00"}
seq: 11
origin: "user"
kind: "user-rule"
asked: "2026-12-13: add a default global rule so agents clone new repos with git-bare-clone"
components: ["rule/global-claude-md"]
evidence: ["tests"]
watches: []
test: ""
queue: "568"
---

## Change

Added a one-line rule to `claude/.claude/CLAUDE.md` instructing agents to clone new repos with `git-bare-clone <url> [dir]` and place manual `git worktree add` targets inside `<dir>/<name>` for bare-layout repos (user approved 2026-12-13).

## Evidence

`bash tests/lint.sh` and `build_changes.py --check` pass.

## Result

Agents default to the bare-repo worktree layout on both personal and work machines without extra prompting.

## Watch

-

## Back-out

Revert the commit.

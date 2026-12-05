---
type: "Change"
change_type: "fixed"
title: "coder_packet: resolve repo root for plans under git dir claude-plans"
description: "coder_packet.py resolves the work-tree root and plan display paths for plans stored under <git dir>/claude-plans/ in plain repos and linked worktrees."
generated: {"by": "antigravity/gemini", "at": "2026-12-05T09:18:54-06:00"}
seq: 2
kind: "fix"
components: ["skill/code"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_coder_packet.py::CoderPacketTest::test_a_plan_under_git_dir_claude_plans_works_in_a_plain_repo_and_a_linked_worktree"
queue: "coder-packet-refuses-every-plan-kept-in-the-git"
---

## Change

- `claude/.claude/scripts/code/coder_packet.py`:
  - Added `repo_root_for_plan(plan)` to resolve the work-tree root when a plan lives under `<git dir>/claude-plans/<slug>/` in either a plain repo (`.git/claude-plans/...`) or a linked worktree (`<main>/.git/worktrees/<name>/claude-plans/...` via its `gitdir` file).
  - Added `display_path(file_path, repo_root)` so plan and `acceptance-criteria.md` paths outside a linked worktree's checkout render as absolute paths instead of raising `ValueError` in `Path.relative_to`.

## Evidence

judgment

## Result

`coder_packet.py` prints the phase packet for plans stored under `<git dir>/claude-plans/` in both plain repos and linked worktrees (`test_coder_packet.py`: 20 tests OK).

## Watch

-

## Back-out

Revert the `coder_packet.py` change.

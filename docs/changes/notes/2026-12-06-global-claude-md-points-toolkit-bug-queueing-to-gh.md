---
type: "Change"
change_type: "changed"
title: "Global CLAUDE.md points toolkit bug queueing to gh_queue.py"
description: "Update the global Bugs and Inefficiencies rule to queue via gh_queue.py new (or gh_queue.py log on the work machine)."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T14:06:24-06:00"}
seq: 6
kind: "user-rule"
components: ["rule/claude-md"]
evidence: ["user ruling"]
watches: []
asked: "2026-12-06: update the global toolkit bug rule to use gh_queue.py new at home and gh_queue.py log on the work machine"
---

## Change

Updated `claude/.claude/CLAUDE.md`:
- § Bugs and Inefficiencies You Notice: point from `build_queue.py new` to `gh_queue.py new` (and `gh_queue.py log` on the work machine, which uses a work `gh` account).
- § Safety Rails: never hand the user a copy-paste `!` command for `land_lane.py`, `dotfiles` merges, or worktree cleanup; ask for a plain "yes" when `merge_gate.py` refuses, then run `land_lane.py` yourself.

## Evidence

User ruled on 2026-12-06 to move the agent-evals queue to GitHub Issues with an offline `queue-inbox.jsonl` dropbox for the work machine.

## Result

Home sessions file toolkit bugs directly to GitHub Issues; work-machine sessions append to `queue-inbox.jsonl` without touching work `gh` auth.

## Watch

-

## Back-out

Revert the single line in `claude/.claude/CLAUDE.md`.

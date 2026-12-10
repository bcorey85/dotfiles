---
type: "Change"
change_type: "fixed"
title: "Close pass checks the rule evidence landing requires"
description: "The close pass reports insufficient rule evidence before review and landing."
generated: {"by": "pi/gpt-5.4", "at": "2026-12-10T00:08:11-06:00"}
seq: 1
kind: "fix"
components: ["skill/close-branch", "script/merge-gate"]
evidence: ["incident"]
watches: []
proof: ["2026-12-10 manual branch command run: phase_change_file.py --branch 7c8ee9f0a^ and --branch 99711b828^ at dotfiles HEAD 498bde36f"]
queue: "359"
---

## Change

`claude/.claude/skills/close-branch/SKILL.md` runs the committed branch change-note check before dispatching reviewers. `claude/.claude/scripts/code/phase_change_file.py` resolves the branch range with `claude/.claude/scripts/lib/review_credit.py`, calls the landing check directly, and prints the paths with missing evidence. The existing no-argument phase check still checks the worktree for a change note.

The shared check in `claude/.claude/scripts/tools/merge_gate.py` rejects malformed evidence values without a traceback.

## Evidence

incident

## Result

On existing dotfiles history, the new command refused a range that lacked evidence for nine edited rule files, and passed the range containing the Pi skill-description change and its note. It also reported an invalid base as an input error. The check did not pull, merge, or push.

## Watch

-

## Back-out

Revert the commit.

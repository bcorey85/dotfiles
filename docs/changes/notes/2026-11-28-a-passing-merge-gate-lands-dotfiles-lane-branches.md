---
type: "Change"
change_type: "added"
title: "A passing merge gate lands dotfiles lane branches on master"
description: "A lane branch that changes only toolkit scripts, their tests and change notes lands on master once one gate command passes every check."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T11:19:17-06:00"}
seq: 1
kind: "user-rule"
components: ["script/merge-gate"]
evidence: ["judgment"]
watches: []
test: ""
asked: "2026-11-28: asked by the user"
proof: []
unmeasured: ""
---

## Change

One committed list names the paths a lane branch may land on master with no user step, and one module owns the files and names that always go to the user. The list grammar is shared with the notes-path list.

## Evidence

The user ruled on 2026-11-28 that dotfiles lane merges no longer wait on the user when a gate passes; the orchestrating session limited the class to the toolkit scripts, their tests and the change notes.

## Result

The path rules exist and are tested. Later changes add the gate command that uses them.

## Watch

None. No intake number reads a landing.

## Back-out

Delete `.claude/merge-gate-paths`, `claude/.claude/scripts/lib/merge_gate_paths.py` and `claude/.claude/scripts/lib/path_list.py`, and restore the grammar functions in `notes_paths.py`.

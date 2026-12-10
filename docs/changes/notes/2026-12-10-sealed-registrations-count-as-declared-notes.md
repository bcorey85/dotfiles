---
type: "Change"
change_type: "fixed"
title: "Sealed registrations count as declared notes"
description: "Adding a `.sealed.txt` registration at a committed notes path no longer makes an otherwise notes-only branch require review."
generated: {"by": "pi/gpt-6.2-sol", "at": "2026-12-10T00:53:39-06:00"}
seq: 3
kind: "fix"
components: ["script/notes-paths"]
evidence: ["census"]
watches: []
test: ""
---

## Change

`claude/.claude/scripts/lib/notes_paths.py` treats `.sealed.txt` as a note only at an entry in the repository's committed `.claude/notes-paths`. The path check and the Git exclusion list use the same suffixes. Other `.txt` files and seals outside declared paths do not qualify as notes.

## Evidence

census

## Result

On a branch adding a registration, its seal and a finding, `push_branch.py --dry-run` changes from refused to allowed. Both controls were outside other push-review exclusions: the dry run still refused ordinary text in a declared notes directory and a seal outside the declared paths.

## Watch

None.

## Back-out

Revert the commit.
